import contextlib
import io
import re
import unittest
from unittest.mock import patch

from backend.claim_analyzer import analyze_claim
from backend.web_retrieval import (
    _entities_refer_to_same_subject,
    _entity_in_sentence,
    _relation_evidence_label,
    _session,
    _tavily_session,
    build_web_queries,
    search_claim,
    search_claims,
)


class EntityMatchingNoRecursionTests(unittest.TestCase):
    """Regression for the mutual-recursion RecursionError.

    Previously _entities_refer_to_same_subject -> _entity_in_sentence ->
    _entities_refer_to_same_subject with identical arguments recursed until
    RecursionError whenever the subject was not an exact substring.
    """

    def test_subject_absent_from_sentence_returns_false_without_recursing(self):
        cases = [
            ("World War I ended on November 11, 1918.", "World War II"),
            ("The American Civil War ended in 1865.", "World War II"),
            ("France borders Spain, Italy, Germany and Belgium.", "Paris"),
            ("The Moon orbits Earth once each month.", "Moon's phases"),
            ("The Earth is round, not flat.", "phases"),
        ]
        for sentence, subject in cases:
            self.assertFalse(_entities_refer_to_same_subject(sentence, subject))

    def test_exact_subject_still_matches(self):
        self.assertTrue(
            _entities_refer_to_same_subject(
                "World War II ended on September 2, 1945.", "World War II"
            )
        )

    def test_generic_head_does_not_match_embedded_compound(self):
        self.assertFalse(
            _entities_refer_to_same_subject(
                "World War I ended on November 11, 1918.", "war"
            )
        )
        self.assertFalse(
            _entities_refer_to_same_subject(
                "The Gulf War ended in 1991.", "war"
            )
        )

    def test_generic_head_matches_bare_war(self):
        self.assertTrue(
            _entities_refer_to_same_subject(
                "The war ended on May 8, 1945.", "war"
            )
        )

    def test_entity_in_sentence_org_guard_does_not_recourse(self):
        self.assertFalse(
            _entity_in_sentence(
                "The National Bell Telephone Company was incorporated in 1879.",
                "Bell Telephone Company",
            )
        )
        self.assertTrue(
            _entity_in_sentence(
                "The Bell Telephone Company was established in 1879.",
                "Bell Telephone Company",
            )
        )

    def test_capital_classification_subject_absent_no_recursion(self):
        label = _relation_evidence_label(
            "CAPITAL",
            "France",
            "capital of",
            "Paris",
            "France borders Spain, Italy, Germany and Belgium.",
            source_title="Wikipedia",
        )
        self.assertNotIn(label, ("SUPPORTS", "CONTRADICTS"))

    def test_general_wwi_evidence_leak_is_irrelevant_not_contradicts(self):
        """A WWI source must NOT contradict a WWII end-date claim (audit Bug 1/2)."""
        for evidence in (
            "World War I ended on November 11, 1918, and its aftermath shaped Europe.",
            "The American Civil War ended in 1865 with the surrender at Appomattox.",
        ):
            label = _relation_evidence_label(
                "GENERAL",
                "World War II",
                "ended on",
                "September 2, 1945",
                evidence,
                source_title="archives.gov",
            )
            self.assertNotEqual("CONTRADICTS", label)


class SearchClaimsInputTests(unittest.TestCase):
    def test_only_tavily_session_bypasses_environment_proxy(self):
        """Tavily must not inherit a broken system proxy; fallbacks still do."""
        self.assertFalse(_tavily_session.trust_env)
        self.assertTrue(_session.trust_env)

    @patch("backend.web_retrieval.search_claim")
    def test_string_is_one_complete_claim(self, mocked_search):
        claim = "Alexander Graham Bell was born in Scotland."
        mocked_search.return_value = {"claim": claim, "analysis": None}

        with contextlib.redirect_stdout(io.StringIO()) as output:
            result = search_claims(claim)

        mocked_search.assert_called_once_with(claim)
        self.assertEqual(result, [{"claim": claim, "analysis": None}])
        self.assertIn("CLAIM 1/1", output.getvalue())

    @patch("backend.web_retrieval.search_claim")
    def test_list_of_strings_remains_multiple_claims(self, mocked_search):
        claims = ["First complete claim.", "Second complete claim."]
        mocked_search.side_effect = lambda claim: {"claim": claim, "analysis": None}

        with contextlib.redirect_stdout(io.StringIO()) as output:
            result = search_claims(claims)

        self.assertEqual(mocked_search.call_args_list[0].args, (claims[0],))
        self.assertEqual(mocked_search.call_args_list[1].args, (claims[1],))
        self.assertEqual([item["claim"] for item in result], claims)
        self.assertIn("CLAIM 2/2", output.getvalue())

    def test_patent_analysis_retains_identifier_and_full_query(self):
        claim = "Alexander Graham Bell was granted U.S. Patent 174,465 for the telephone on March 7, 1876."
        analysis = analyze_claim(claim)

        self.assertEqual(analysis.claim_type, "PATENT")
        self.assertIn("174465", analysis.object)
        self.assertIn(claim, build_web_queries(claim, analysis))
        self.assertEqual(
            _relation_evidence_label(
                analysis.claim_type, analysis.subject, analysis.relation, analysis.object, claim
            ),
            "SUPPORTS",
        )

    @patch("backend.web_retrieval.search_web_query")
    def test_multiple_claims_receive_independent_evidence(self, mocked_query):
        birth_claim = "Alexander Graham Bell was born in Scotland."
        patent_claim = "Alexander Graham Bell was granted U.S. Patent 174,465 for the telephone on March 7, 1876."

        def provider(query, claim="", analysis=None):
            if claim == birth_claim:
                source = {
                    "title": "Bell biography", "url": "https://loc.gov/bell-birth",
                    "source": "loc.gov", "snippet": "Alexander Graham Bell was born in Edinburgh, Scotland.",
                    "text": "Alexander Graham Bell was born in Edinburgh, Scotland.",
                    "search_provider": "tavily", "tavily_score": 0.9,
                    "source_quality": 1.0, "source_quality_tier": "VERY_HIGH",
                }
            else:
                source = {
                    "title": "Patent record", "url": "https://uspto.gov/bell-patent",
                    "source": "uspto.gov", "snippet": patent_claim,
                    "text": patent_claim, "search_provider": "tavily", "tavily_score": 0.9,
                    "source_quality": 1.0, "source_quality_tier": "VERY_HIGH",
                }
            return {
                "results": [source], "error": None, "retrieval_status": "SUCCESS",
                "retrieval_telemetry": {"providers_with_results": ["tavily"]},
            }

        mocked_query.side_effect = provider
        with patch("backend.web_retrieval.MAX_QUERIES", 1), patch("backend.web_retrieval.WEB_REQUEST_DELAY", 0), contextlib.redirect_stdout(io.StringIO()):
            results = search_claims([birth_claim, patent_claim])

        self.assertEqual([item["verdict"]["verdict"] for item in results], ["TRUE", "TRUE"])
        self.assertTrue(all(item["verdict"]["confidence"] > 0 for item in results))
        self.assertIsNot(results[0]["results"], results[1]["results"])
        self.assertNotEqual(results[0]["results"][0]["url"], results[1]["results"][0]["url"])

    @patch("backend.web_retrieval.search_web_query")
    def test_insufficient_evidence_remains_uncertain(self, mocked_query):
        mocked_query.return_value = {
            "results": [{
                "title": "Bell biography", "url": "https://loc.gov/bell", "source": "loc.gov",
                "snippet": "Alexander Graham Bell studied sound.", "text": "Alexander Graham Bell studied sound.",
                "search_provider": "tavily", "source_quality": 1.0,
                "source_quality_tier": "VERY_HIGH",
            }],
            "error": None, "retrieval_status": "SUCCESS",
            "retrieval_telemetry": {"providers_with_results": ["tavily"]},
        }
        with patch("backend.web_retrieval.MAX_QUERIES", 1), contextlib.redirect_stdout(io.StringIO()):
            result = search_claim("Alexander Graham Bell was born in Scotland.")
        self.assertEqual(result["verdict"]["verdict"], "UNCERTAIN")
        self.assertEqual(result["verdict"]["confidence"], 0.0)

    def test_capital_claim_is_normalized_in_both_word_orders(self):
        """Both phrasings of a capital claim must produce the same analysis."""
        expected = {"subject": "France", "relation": "capital of", "object": "Paris"}
        for claim in (
            "The capital of France is Paris.",
            "Paris is the capital of France.",
        ):
            analysis = analyze_claim(claim)
            self.assertEqual(analysis.claim_type, "CAPITAL")
            self.assertEqual(analysis.subject, expected["subject"])
            self.assertEqual(analysis.relation, expected["relation"])
            self.assertEqual(analysis.object, expected["object"])

    def test_capital_claim_supports_explicit_pairing_in_either_order(self):
        """Direct assertion is SUPPORTS, and word order does not matter."""
        for claimed_sentence in (
            "The capital of France is Paris.",
            "Paris is the capital of France.",
        ):
            analysis = analyze_claim(claimed_sentence)
            for evidence in (
                "Paris is the capital of France.",
                "The capital of France is Paris.",
                "France's capital is Paris.",
                "Paris is the capital and largest city of France.",
                "The capital of France has been Paris since its liberation in 1944.",
                "Paris, the capital of France, is renowned for its landmarks.",
            ):
                self.assertEqual(
                    _relation_evidence_label(
                        analysis.claim_type,
                        analysis.subject,
                        analysis.relation,
                        analysis.object,
                        evidence,
                    ),
                    "SUPPORTS",
                )

    def test_capital_claim_scans_whole_evidence_before_deciding(self):
        """A late direct assertion wins even when an earlier sentence co-occurs."""
        analysis = analyze_claim("The capital of France is Paris.")
        self.assertEqual(
            _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                "France is a country in Western Europe. Paris is the capital of France.",
            ),
            "SUPPORTS",
        )
        self.assertEqual(
            _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                "France is a country in Western Europe. Paris is not the capital of France.",
            ),
            "CONTRADICTS",
        )

    def test_capital_claim_explicit_denial_contradicts(self):
        """An explicit denial of the claimed pairing is CONTRADICTS."""
        analysis = analyze_claim("The capital of France is Paris.")
        for evidence in (
            "Paris is not the capital of France.",
            "The capital of France is not Paris.",
        ):
            self.assertEqual(
                _relation_evidence_label(
                    analysis.claim_type,
                    analysis.subject,
                    analysis.relation,
                    analysis.object,
                    evidence,
                ),
                "CONTRADICTS",
            )

    def test_capital_claim_mere_cooccurrence_is_not_support(self):
        """Unrelated France material mentioning both entities must not be SUPPORTS."""
        analysis = analyze_claim("The capital of France is Paris.")
        for evidence in (
            "France is a country in Western Europe; its largest cities include Paris and Lyon.",
            "France is a country in Western Europe.",
        ):
            label = _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                evidence,
            )
            self.assertNotEqual(label, "SUPPORTS")
            self.assertNotEqual(label, "CONTRADICTS")


class GeneralClaimsInputTests(unittest.TestCase):
    def test_general_date_claim_year_value_supported_by_full_date(self):
        """'ended in 1945' is supported by evidence stating the same event's full date."""
        analysis = analyze_claim("World War II ended in 1945.")
        self.assertEqual(
            _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                "World War II ended September 2, 1945 when Japan surrendered.",
            ),
            "SUPPORTS",
        )

    def test_general_date_claim_exact_date_supported(self):
        """'ended September 2, 1945' is supported by evidence stating that exact date."""
        analysis = analyze_claim("World War II ended September 2, 1945.")
        for evidence in (
            "World War II ended September 2, 1945.",
            "World War II was the largest conflict in history. The war ended September 2, 1945.",
        ):
            self.assertEqual(
                _relation_evidence_label(
                    analysis.claim_type,
                    analysis.subject,
                    analysis.relation,
                    analysis.object,
                    evidence,
                ),
                "SUPPORTS",
            )

    def test_general_date_claim_conflicting_date_contradicts(self):
        """An explicit different date for the same subject+predicate is CONTRADICTS."""
        analysis = analyze_claim("World War II ended September 2, 1945.")
        self.assertEqual(
            _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                "World War II ended September 3, 1939.",
            ),
            "CONTRADICTS",
        )

    def test_general_year_claim_specific_date_within_year_supports(self):
        """'ended in 1945' is supported by a specific date anywhere inside 1945."""
        analysis = analyze_claim("World War II ended in 1945.")
        for evidence in (
            "World War II ended on September 2, 1945.",
            "World War II ended on 2 September 1945.",
        ):
            self.assertEqual(
                _relation_evidence_label(
                    analysis.claim_type,
                    analysis.subject,
                    analysis.relation,
                    analysis.object,
                    evidence,
                ),
                "SUPPORTS",
            )

    def test_general_year_claim_different_year_contradicts(self):
        """A specific end date outside the claimed year is CONTRADICTS."""
        analysis = analyze_claim("World War II ended in 1945.")
        self.assertEqual(
            _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                "World War II ended on August 15, 1946.",
            ),
            "CONTRADICTS",
        )

    def test_general_year_claim_unrelated_1945_date_is_context(self):
        """An unrelated date from the claimed year must be neither SUPPORTS nor
        CONTRADICTS; support requires the date to attach to the claimed predicate."""
        analysis = analyze_claim("World War II ended in 1945.")
        for evidence in (
            "World War II drew the great powers into conflict. "
            "The United Nations was established on 24 October 1945.",
            "World War II mobilized over 100 million people in 1945.",
        ):
            label = _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                evidence,
            )
            self.assertNotEqual(label, "SUPPORTS")
            self.assertNotEqual(label, "CONTRADICTS")

    def test_general_year_claim_support_wins_over_cooccurring_contradiction(self):
        """When an in-year specific date coexists with a different-date sentence
        in the same evidence unit, the in-range sentence supports the claim and
        the different date must not override it (sentence order must not matter)."""
        analysis = analyze_claim("World War II ended in 1945.")
        for evidence in (
            "World War II ended on September 2, 1945. The legal state of war ended in 1947.",
            "The legal state of war ended in 1947. World War II ended on September 2, 1945.",
        ):
            self.assertEqual(
                _relation_evidence_label(
                    analysis.claim_type,
                    analysis.subject,
                    analysis.relation,
                    analysis.object,
                    evidence,
                ),
                "SUPPORTS",
            )

    def test_general_claim_unrelated_passage_is_not_support(self):
        """An unrelated World War II passage must not support a dated end claim."""
        analysis = analyze_claim("World War II ended September 2, 1945.")
        label = _relation_evidence_label(
            analysis.claim_type,
            analysis.subject,
            analysis.relation,
            analysis.object,
            "World War II involved the Axis powers fighting the Allies in Europe.",
        )
        self.assertNotEqual(label, "SUPPORTS")
        self.assertNotEqual(label, "CONTRADICTS")

    def test_general_claim_non_date_value_supported_and_denied(self):
        """Ordinary copular facts are supported by re-assertion and contradicted by denial."""
        analysis = analyze_claim("The Earth is round.")
        self.assertEqual(
            _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                "The Earth is round, not flat.",
            ),
            "SUPPORTS",
        )
        self.assertEqual(
            _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                "The Earth is not round.",
            ),
            "CONTRADICTS",
        )

    def test_anaphoric_commentary_not_a_standalone_claim(self):
        """A demonstrative tail like 'This date is generally considered...' must not
        become a standalone claim that has lost its referent."""
        from backend.verification.claim_extractor import ClaimExtractor

        answer = (
            "World War II ended in 1945.\n\n"
            "In Europe: V-E Day on May 8, 1945, when Nazi Germany formally surrendered.\n\n"
            "In the Pacific: V-J Day on September 2, 1945, when Japan signed the "
            "instrument of surrender aboard the USS Missouri.\n\n"
            "This date is generally considered the official end of World War II."
        )
        claims = ClaimExtractor().extract_claims(answer)

        self.assertIn("World War II ended in 1945.", claims)
        self.assertNotIn(
            "This date is generally considered the official end of World War II.",
            claims,
        )
        for claim in claims:
            self.assertIsNone(
                re.search(r"^(?:this|that|these|those)\s", claim, flags=re.IGNORECASE)
            )

    def test_anaphoric_subject_claim_extracts_subject_and_predicate(self):
        """A claim opening with 'The war/the conflict' keeps the common noun as
        its subject; the date becomes the value and the true verb the relation."""
        analysis = analyze_claim("The war ended in 1945.")
        self.assertEqual("war", analysis.subject)
        self.assertIn("ended", analysis.relation)
        self.assertEqual("1945", analysis.object)

        analysis = analyze_claim(
            "The war concluded with Victory over Japan Day (V-J Day) on September 2, 1945."
        )
        self.assertEqual("war", analysis.subject)
        self.assertIn("concluded", analysis.relation)
        self.assertIn("September 2, 1945", analysis.object)

        analysis = analyze_claim(
            "Thus, the conflict officially ended with Japan's surrender on 2 September 1945."
        )
        self.assertEqual("conflict", analysis.subject)
        self.assertIn("ended", analysis.relation)
        self.assertTrue(
            "September 2, 1945" in analysis.object
            or "2 September 1945" in analysis.object
        )

    def test_unrelated_war_page_does_not_contradict_anaphoric_claim(self):
        """A page about a different war ('Six-Day War ends June 10, 1967') must
        not CONTRADICTS a claimed V-E Day date of May 8, 1945."""
        analysis = analyze_claim(
            "The war ended with Victory in Europe Day (V-E Day) on May 8, 1945."
        )
        label = _relation_evidence_label(
            analysis.claim_type,
            analysis.subject,
            analysis.relation,
            analysis.object,
            "Six-Day War ends | June 10, 1967 | HISTORY. "
            "The Six-Day War between Israel and its Arab neighbors ends with a "
            "United Nations-brokered cease-fire. Peacekeepers left on May 19.",
        )
        self.assertNotEqual("CONTRADICTS", label)


class GeneralScientificExtractionTests(unittest.TestCase):
    """Regression for the Moon audit (Bug 3): subject pollution, and empty
    relation/object on non-copular non-date claims, fixed generically."""

    def test_never_produces_extracts_clean_subject_relation_object(self):
        analysis = analyze_claim("The Moon never produces its own light.")
        self.assertEqual("Moon", analysis.subject)
        self.assertEqual("never produces", analysis.relation)
        self.assertEqual("its own light", analysis.object)

    def test_simply_reflects_extracts_clean_parts(self):
        analysis = analyze_claim("The Moon simply reflects sunlight.")
        self.assertEqual("Moon", analysis.subject)
        self.assertEqual("simply reflects", analysis.relation)
        self.assertEqual("sunlight", analysis.object)

    def test_has_claim_extracts_have_relation_and_object(self):
        analysis = analyze_claim("The Moon has phases.")
        self.assertEqual("Moon", analysis.subject)
        self.assertEqual("has", analysis.relation)
        self.assertEqual("phases", analysis.object)

    def test_reflects_claim_extracts_parts(self):
        analysis = analyze_claim("The Moon reflects sunlight.")
        self.assertEqual("Moon", analysis.subject)
        self.assertEqual("reflects", analysis.relation)
        self.assertEqual("sunlight", analysis.object)

    def test_does_not_produce_extracts_parts(self):
        analysis = analyze_claim("The Moon does not produce its own light.")
        self.assertEqual("Moon", analysis.subject)
        self.assertEqual("does not produce", analysis.relation)
        self.assertEqual("its own light", analysis.object)

    def test_negated_copular_keeps_polarity_on_relation(self):
        analysis = analyze_claim("The Moon's phases are not caused by Earth's shadow.")
        self.assertEqual("Moon's phases", analysis.subject)
        self.assertIn("not", analysis.relation)
        self.assertEqual("caused by Earth's shadow", analysis.object)

    def test_misconception_claim_does_not_collapse_with_positive(self):
        """'A common misconception is that X' is represented differently from
        the positive assertion 'X' so the two never verify as the same fact."""
        positive = analyze_claim("The phases are caused by Earth's shadow.")
        misconception = analyze_claim(
            "A common misconception is that the phases are caused by Earth's shadow."
        )
        self.assertNotEqual(misconception.subject, positive.subject)
        self.assertNotEqual(misconception.relation, positive.relation)
        self.assertNotEqual(misconception.object, positive.object)

    def test_negated_claim_supported_by_negated_evidence(self):
        analysis = analyze_claim("The Moon never produces its own light.")
        self.assertEqual(
            _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                "The Moon never produces its own light; it reflects sunlight from the Sun.",
            ),
            "SUPPORTS",
        )
        self.assertEqual(
            _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                "The Moon does not produce its own light, merely reflecting the Sun's.",
            ),
            "SUPPORTS",
        )

    def test_negated_claim_contradicted_by_positive_assertion(self):
        analysis = analyze_claim("The Moon never produces its own light.")
        label = _relation_evidence_label(
            analysis.claim_type,
            analysis.subject,
            analysis.relation,
            analysis.object,
            "The Moon produces its own light from sources deep inside the surface.",
        )
        self.assertEqual("CONTRADICTS", label)

    def test_negative_copular_polarity_verification(self):
        claim = "The Moon's phases are not caused by Earth's shadow."
        analysis = analyze_claim(claim)
        self.assertEqual(
            _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                "The Moon's phases are not caused by Earth's shadow.",
            ),
            "SUPPORTS",
        )
        self.assertEqual(
            _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                "The Moon's phases are caused by Earth's shadow.",
            ),
            "CONTRADICTS",
        )

    def test_positive_copular_polarity_verification(self):
        claim = "The phases are caused by Earth's shadow."
        analysis = analyze_claim(claim)
        self.assertEqual(
            _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                "The phases are caused by Earth's shadow.",
            ),
            "SUPPORTS",
        )
        self.assertEqual(
            _relation_evidence_label(
                analysis.claim_type,
                analysis.subject,
                analysis.relation,
                analysis.object,
                "The Moon's phases are not caused by Earth's shadow.",
            ),
            "CONTRADICTS",
        )

    def test_leading_multitoken_subject_beats_incidental_entity(self):
        """'Victory in Europe Day' must be the subject, never the incidental
        entity 'Europe Day', otherwise unrelated Europe-Day pages would look
        like direct evidence for a V-E Day claim."""
        analysis = analyze_claim(
            "Victory in Europe Day (V-E Day) was celebrated on May 8, 1945, "
            "when Nazi Germany formally surrendered."
        )
        self.assertEqual("Victory in Europe Day", analysis.subject)

    def test_incidental_entity_page_does_not_contradict(self):
        analysis = analyze_claim(
            "Victory in Europe Day (V-E Day) was celebrated on May 8, 1945, "
            "when Nazi Germany formally surrendered."
        )
        label = _relation_evidence_label(
            analysis.claim_type,
            analysis.subject,
            analysis.relation,
            analysis.object,
            "Europe Day is a public holiday for employees of European Union "
            "institutions. Europe Day recalls the Schuman Declaration of 9 May 1950.",
            source_title="Europe Day - Wikipedia",
        )
        self.assertNotEqual("CONTRADICTS", label)
        self.assertNotEqual("SUPPORTS", label)

    def test_event_date_anniversary_aside_is_not_contradiction(self):
        """A page that states the claimed date and separately mentions the
        same predicate with a later year ("was celebrated in 2020") must not
        be CONTRADICTS: anniversary observations are supplementary, not
        denials of the original event date."""
        analysis = analyze_claim(
            "Victory in Europe Day (V-E Day) was celebrated on May 8 1945."
        )
        label = _relation_evidence_label(
            analysis.claim_type,
            analysis.subject,
            analysis.relation,
            analysis.object,
            "Victory in Europe Day is the day celebrating the formal acceptance "
            "by the Allies of Nazi Germany\u2019s unconditional surrender of its "
            "armed forces on Tuesday, 8 May 1945; it marked the official "
            "cessation of all German military operations. In 2020, V-E Day was "
            "celebrated amid the COVID-19 pandemic.",
            source_title="Victory in Europe Day - Wikipedia",
        )
        self.assertNotEqual("CONTRADICTS", label)

    def test_event_date_alternative_date_alone_is_contradiction(self):
        """A unit that re-asserts the claimed predicate with a fully different
        date and never mentions the claimed date is a genuine contradiction."""
        analysis = analyze_claim(
            "Victory in Europe Day (V-E Day) was celebrated on May 8 1945."
        )
        label = _relation_evidence_label(
            analysis.claim_type,
            analysis.subject,
            analysis.relation,
            analysis.object,
            "Victory in Europe Day was celebrated on 9 May 1945 in Moscow, "
            "where the surrender ceremony was repeated after the Berlin signing.",
            source_title="Another Source",
        )
        self.assertEqual("CONTRADICTS", label)


if __name__ == "__main__":
    unittest.main()
