"""Regression tests for the Bell birthplace/birth-date classification fixes.

The reported incident: for the question "Where was Alexander Graham Bell born?",
both models answered "Alexander Graham Bell was born in Edinburgh, Scotland,
on March 3, 1847." while a BBC source stating "Alexander Graham Bell was born
on 3 March 1847 in Edinburgh" was labeled "Contradicts HIGH", and the equally
supported birth-date claim stayed permanently UNCERTAIN.
"""
import contextlib
import io
import unittest
from unittest.mock import patch

from backend.claim_analyzer import (
    BIRTH_DATE_FULL_RE,
    analyze_claim,
)
from backend.model_comparison.orchestrator import (
    ModelComparisonOrchestrator,
    ModelDefinition,
    score_verified_answer,
)
from backend.web_retrieval import (
    _relation_evidence_label,
    aggregate_claim_verdict,
    search_claim,
    search_claims,
)


def birthplace_label(claimed: str, evidence: str, source_title: str = "") -> str:
    return _relation_evidence_label(
        "BIRTHPLACE",
        "Alexander Graham Bell",
        "born",
        claimed,
        evidence,
        source_title=source_title,
    )


def birthdate_label(claimed: str, evidence: str, source_title: str = "") -> str:
    return _relation_evidence_label(
        "BIRTHDATE",
        "Alexander Graham Bell",
        "born",
        claimed,
        evidence,
        source_title=source_title,
    )


class BirthplaceEvidenceLabelTests(unittest.TestCase):
    def test_same_place_at_different_granularity_supports(self):
        """'born in Edinburgh' for a claim of 'Edinburgh, Scotland' is SUPPORTS."""
        self.assertEqual(
            birthplace_label(
                "Edinburgh, Scotland",
                "Alexander Graham Bell was born on 3 March 1847 in Edinburgh.",
                source_title="Alexander Graham Bell - BBC History",
            ),
            "SUPPORTS",
        )

    def test_bbc_snippet_with_education_clause_supports(self):
        """The reported BBC snippet must SUPPORT the birthplace claim.

        The trailing 'and educated there and in london' clause is a later-life
        education note, NOT a second birthplace. Historically the greedy
        extraction swallowed both places and returned CONTRADICTS; the
        'Edinburgh, Scotland' claim was then shown as Contradicts HIGH in the
        UI while the same source supported the date claim.
        """
        bbc = (
            "alexander graham bell was born on 3 march 1847 in edinburgh "
            "and educated there and in london."
        )
        for claimed in ("Edinburgh, Scotland", "Edinburgh"):
            self.assertEqual(
                birthplace_label(
                    claimed,
                    bbc,
                    source_title="BBC - History - Alexander Graham Bell",
                ),
                "SUPPORTS",
            )

    def test_claimed_city_as_education_place_is_not_birthplace(self):
        """London appears only as an education place, so it is not the birthplace.

        The anchor-to-birth-verb rule must NOT report 'born in London' as
        supported because 'in london' follows 'educated there and'. The flip
        side of the reported bug is a false SUPPORTS.
        """
        bbc = (
            "alexander graham bell was born on 3 march 1847 in edinburgh "
            "and educated there and in london."
        )
        self.assertEqual(
            birthplace_label(
                "London",
                bbc,
                source_title="BBC - History - Alexander Graham Bell",
            ),
            "CONTRADICTS",
        )

    def test_em_dash_britannica_summary_supports(self):
        """The Britannica 'born ... , Edinburgh, Scotland - died ...' summary.

        The one-line encyclopedic summary appends the death place after an
        em-dash: ``(born March 3, 1847, Edinburgh, Scotland - died August 2,
        1922, Beinn Bhreagh, Cape Breton Island, Nova Scotia, Canada)``. The
        older regex looked for the first ``in/at`` anywhere after ``born`` and
        matched the later-life clause "... in Canada ...", so the birthplace
        claim was mislabeled CONTRADICTS and shown as Contradicts HIGH. The
        birth region must stop at the em-dash / clause boundary and never let a
        death (or education, or "lived in") place become the birthplace.
        """
        britannica = (
            "(more) see all videos for this article alexander graham bell "
            "(born march 3, 1847, edinburgh, scotland\u2014died august 2, 1922, "
            "beinn bhreagh, cape breton island, nova scotia, canada ) was an "
            "inventor, scientist, and teacher of the deaf whose foremost "
            "accomplishments, during a life lived in canada and the united "
            "states , were the invention of the telephone (patented in 1876)."
        )
        for claimed in ("Edinburgh, Scotland", "Edinburgh", "Scotland"):
            self.assertEqual(
                birthplace_label(
                    claimed,
                    britannica,
                    source_title="Britannica - Alexander Graham Bell",
                ),
                "SUPPORTS",
            )
        self.assertEqual(
            birthplace_label(
                "Beinn Bhreagh",
                britannica,
                source_title="Britannica - Alexander Graham Bell",
            ),
            "CONTRADICTS",
        )

    def test_wikipedia_infobox_alt_name_is_not_birthplace(self):
        """'born Alexander Bell; March 3, 1847 - August 2, 1922' is a NAME.

        Wikipedia lead infoboxes say ``... ; born Alexander Bell; March 3,
        1847 - August 2, 1922 ...`` where the original name is not a place.
        The infobox value ends at a semicolon (followed by the birth-death
        range), so it must not be treated as the birthplace and must not be a
        CONTRADICTS against a claim of "Edinburgh, Scotland" (which the same
        article states later).
        """
        wikipedia = (
            "alexander graham bell (/ˈɡreɪ.əm/); born alexander bell; march "
            "3, 1847 - august 2, 1922) was a scottish-born canadian-american "
            "inventor, scientist, and engineer who is credited with patenting "
            "the first practical telephone."
        )
        self.assertEqual(
            birthplace_label(
                "Edinburgh, Scotland",
                wikipedia,
                source_title="Wikipedia - Alexander Graham Bell",
            ),
            "CONTEXT",
        )
        self.assertEqual(
            birthplace_label(
                "Alexander Bell",
                wikipedia,
                source_title="Wikipedia - Alexander Graham Bell",
            ),
            "CONTEXT",
        )

    def test_hyphenated_born_adjective_is_not_a_birthsite(self):
        """'... was a Scottish-born British-Canadian-American ...'.

        In "a scottish-born british-canadian-american teacher", the word
        ``born`` is glued to an adjective by a hyphen; it is not a birth
        statement, so it must not yield a phantom birthplace that then
        contradicts the claim ("British-Canadian-American").
        """
        self.assertEqual(
            birthplace_label(
                "Edinburgh, Scotland",
                "alexander graham bell (march 3, 1847 - august 2, 1922) was a "
                "scottish-born british-canadian-american teacher, scientist, "
                "and inventor.",
                source_title="Simple English Wikipedia - Alexander Graham Bell",
            ),
            "CONTEXT",
        )

    def test_claimed_place_contained_in_evidence_supports(self):
        self.assertEqual(
            birthplace_label(
                "Scotland",
                "Alexander Graham Bell was born on 3 March 1847 in Edinburgh, Scotland.",
            ),
            "SUPPORTS",
        )

    def test_different_city_contradicts(self):
        self.assertEqual(
            birthplace_label(
                "Edinburgh",
                "Alexander Graham Bell was born in London.",
            ),
            "CONTRADICTS",
        )

    def test_different_country_contradicts(self):
        self.assertEqual(
            birthplace_label(
                "India",
                "Alexander Graham Bell was born in Edinburgh, Scotland.",
            ),
            "CONTRADICTS",
        )

    def test_exact_supporting_evidence_is_supports(self):
        self.assertEqual(
            birthplace_label(
                "Edinburgh, Scotland",
                "Alexander Graham Bell was born in Edinburgh, Scotland.",
            ),
            "SUPPORTS",
        )

    def test_exact_different_birthplace_contradicts(self):
        self.assertEqual(
            birthplace_label(
                "Edinburgh, Scotland",
                "Alexander Graham Bell was born in London, England.",
            ),
            "CONTRADICTS",
        )

    def test_truncated_month_date_is_context_not_contradicts(self):
        """ABSENCE OF SUPPORT != CONTRADICTION.

        'born Mar. 3, 1847' establishes a birth DATE but no birthplace; it must
        never be turned into CONTRADICTS just because Edinburgh is absent.
        """
        for evidence in (
            "Alexander Graham Bell was born Mar. 3, 1847.",
            "Alexander Graham Bell was born on Mar. 3, 1847.",
        ):
            self.assertEqual(
                birthplace_label(
                    "Edinburgh, Scotland",
                    evidence,
                ),
                "CONTEXT",
            )

    def test_truncated_bare_month_is_context_not_contradicts(self):
        """A snippet cut mid-date ('... was born mar.') has no birthplace."""
        self.assertEqual(
            birthplace_label(
                "Edinburgh, Scotland",
                "alexander graham bell alexander graham bell, a scottish/"
                "american/canadian inventor, was born mar.",
                source_title="Linda Hall Library - Alexander Graham Bell",
            ),
            "CONTEXT",
        )

    def test_abbreviated_month_date_with_place_supports(self):
        """Month abbreviation must not fragment 'born Mar. 3, 1847, in Edinburgh'."""
        self.assertEqual(
            birthplace_label(
                "Edinburgh, Scotland",
                "Alexander Graham Bell, a Scottish/American/Canadian inventor, "
                "was born Mar. 3, 1847, in Edinburgh.",
            ),
            "SUPPORTS",
        )

    def test_birthplace_with_later_move_clause_supports(self):
        self.assertEqual(
            birthplace_label(
                "Edinburgh, Scotland",
                "Alexander Graham Bell was born in Edinburgh, Scotland, and "
                "later moved to Canada.",
            ),
            "SUPPORTS",
        )

    def test_related_but_insufficient_evidence_is_context(self):
        """'developed the telephone' is relevant context, never a contradiction."""
        label = birthplace_label(
            "Edinburgh",
            "Alexander Graham Bell developed the telephone in his laboratory.",
        )
        self.assertEqual(label, "CONTEXT")

    def test_same_claim_and_evidence_label_is_deterministic(self):
        """THE SAME CLAIM + THE SAME EVIDENCE must always yield ONE label."""
        bbc = (
            "alexander graham bell was born on 3 march 1847 in edinburgh "
            "and educated there and in london."
        )
        results = {
            birthplace_label(
                "Edinburgh, Scotland",
                bbc,
                source_title="BBC - History - Alexander Graham Bell",
            )
            for _ in range(3)
        }
        self.assertEqual(results, {"SUPPORTS"})

    def test_supporting_bbc_goes_only_to_supporting_list(self):
        """A supporting BBC source must land only in supporting_sources.

        This mirrors the claim-card split the UI renders
        (``ResponseVerifier.verify``): ``supporting_sources`` are evidence with
        ``evidence_label == SUPPORTS`` and ``contradicting_sources`` with
        ``labels == CONTRADICTS``. One evidence object cannot be both.
        """
        from backend.verification.response_verifier import ResponseVerifier

        bbc = (
            "alexander graham bell was born on 3 march 1847 in edinburgh "
            "and educated there and in london."
        )
        evidence = ResponseVerifier._source({
            "title": "BBC - History - Alexander Graham Bell",
            "url": "https://www.bbc.co.uk/history/historic_figures/bell_alexander_graham.shtml",
            "source": "bbc.co.uk",
            "evidence_label": birthplace_label(
                "Edinburgh, Scotland",
                bbc,
                source_title="BBC - History - Alexander Graham Bell",
            ),
            "evidence_basis": bbc,
            "snippet": bbc,
            "evidence_score": 0.8,
        })

        supporting_sources = [
            item for item in [evidence] if item["evidence_label"] == "SUPPORTS"
        ]
        contradicting_sources = [item for item in [evidence] if item["evidence_label"] == "CONTRADICTS"]

        self.assertEqual(supporting_sources, [evidence])
        self.assertEqual(contradicting_sources, [])


class BirthDateEvidenceLabelTests(unittest.TestCase):
    def test_full_date_in_alternate_order_supports(self):
        self.assertEqual(
            birthdate_label(
                "March 3, 1847",
                "Alexander Graham Bell was born on 3 March 1847 in Edinburgh, Scotland.",
            ),
            "SUPPORTS",
        )

    def test_same_written_order_supports(self):
        self.assertEqual(
            birthdate_label(
                "3 March 1847",
                "Alexander Graham Bell was born on March 3, 1847.",
            ),
            "SUPPORTS",
        )

    def test_year_only_claim_is_supported_by_full_date(self):
        self.assertEqual(
            birthdate_label(
                "1847",
                "Alexander Graham Bell was born on 3 March 1847.",
            ),
            "SUPPORTS",
        )

    def test_different_explicit_date_contradicts(self):
        self.assertEqual(
            birthdate_label(
                "March 3, 1847",
                "Alexander Graham Bell was born on 2 August 1922 in Nova Scotia.",
            ),
            "CONTRADICTS",
        )

    def test_death_date_is_not_a_birth_date_contradiction(self):
        """A later death date in the same sentence must not flip the verdict."""
        self.assertEqual(
            birthdate_label(
                "March 3, 1847",
                "Alexander Graham Bell was born on 3 March 1847 and died on 2 August 1922.",
            ),
            "SUPPORTS",
        )

    def test_regex_matches_both_written_orders(self):
        self.assertIsNotNone(BIRTH_DATE_FULL_RE.search("He was born on 4 March 1847"))
        self.assertIsNotNone(BIRTH_DATE_FULL_RE.search("He was born on March 4, 1847"))
        self.assertIsNone(BIRTH_DATE_FULL_RE.search("He was born in Edinburgh"))


class ClaimAnalyzerDetectionTests(unittest.TestCase):
    def test_birth_date_claim_is_detected(self):
        analysis = analyze_claim("Alexander Graham Bell was born on March 3, 1847.")
        self.assertEqual(analysis.claim_type, "BIRTHDATE")
        self.assertEqual(analysis.relation, "born")
        self.assertIn("March 3, 1847", analysis.object)

    def test_day_first_birth_date_is_detected(self):
        analysis = analyze_claim("Alexander Graham Bell was born on 3 March 1847.")
        self.assertEqual(analysis.claim_type, "BIRTHDATE")
        self.assertIn("3 March 1847", analysis.object)

    def test_year_only_birth_claim_is_detected(self):
        analysis = analyze_claim("Alexander Graham Bell was born in 1847.")
        self.assertEqual(analysis.claim_type, "BIRTHDATE")
        self.assertEqual(analysis.object, "1847")

    def test_locality_claim_remains_birthplace(self):
        analysis = analyze_claim("Alexander Graham Bell was born in Edinburgh, Scotland.")
        self.assertEqual(analysis.claim_type, "BIRTHPLACE")
        self.assertEqual(analysis.object, "Edinburgh, Scotland")

    def test_extracted_place_and_date_claims_classify_independently(self):
        from backend.verification.claim_extractor import ClaimExtractor

        claims = ClaimExtractor(None).extract_claims(
            "Alexander Graham Bell was born in Edinburgh, Scotland, on March 3, 1847."
        )
        self.assertEqual(len(claims), 2)
        place_analysis = analyze_claim(claims[0])
        date_analysis = analyze_claim(claims[1])
        self.assertEqual(place_analysis.claim_type, "BIRTHPLACE")
        self.assertEqual(place_analysis.object, "Edinburgh, Scotland")
        self.assertEqual(date_analysis.claim_type, "BIRTHDATE")
        self.assertIn("March 3, 1847", date_analysis.object)


class MultipleSupportingSourcesTests(unittest.TestCase):
    def test_multiple_supporting_sources_without_contradiction_stay_true(self):
        verdict = aggregate_claim_verdict([
            {"evidence_label": "SUPPORTS", "evidence_score": 0.64},
            {"evidence_label": "SUPPORTS", "evidence_score": 0.58},
        ])
        self.assertEqual(verdict["verdict"], "TRUE")
        self.assertEqual(verdict["contradicting_sources"], 0)

    def test_bbc_and_library_snippets_are_not_labeled_contradicting(self):
        snippets = [
            "Alexander Graham Bell was born on 3 March 1847 in Edinburgh.",
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
        ]
        for snippet in snippets:
            self.assertEqual(
                birthplace_label("Edinburgh, Scotland", snippet),
                "SUPPORTS",
            )


class OrderingAndConfidenceTests(unittest.TestCase):
    def _label(self, claim_type, claimed, evidence):
        return _relation_evidence_label(
            claim_type,
            "Alexander Graham Bell" if claim_type in {"BIRTHDATE", "BIRTHPLACE"} else "Bell Telephone Company",
            "born" if claim_type in {"BIRTHDATE", "BIRTHPLACE"} else "established",
            claimed,
            evidence,
            source_title="",
        )

    def test_birthdate_support_wins_regardless_of_sentence_order(self):
        evid1 = ("Alexander Graham Bell was born on March 7, 1847. "
                 "Alexander Graham Bell was born on March 3, 1847.")
        evid2 = ("Alexander Graham Bell was born on March 3, 1847. "
                 "Alexander Graham Bell was born on March 7, 1847.")
        for evidence in (evid1, evid2):
            self.assertEqual(
                self._label("BIRTHDATE", "March 3, 1847", evidence),
                "SUPPORTS",
            )

    def test_founding_support_wins_regardless_of_sentence_order(self):
        evid1 = ("The Bell Telephone Company was incorporated in 1880. "
                 "The Bell Telephone Company was established in 1877.")
        evid2 = ("The Bell Telephone Company was established in 1877. "
                 "The Bell Telephone Company was incorporated in 1880.")
        for evidence in (evid1, evid2):
            self.assertEqual(
                self._label("FOUNDING", "1877", evidence),
                "SUPPORTS",
            )

    def test_birthplace_support_wins_regardless_of_sentence_order(self):
        evid1 = ("Alexander Graham Bell was born in London. "
                 "Alexander Graham Bell was born in Edinburgh.")
        evid2 = ("Alexander Graham Bell was born in Edinburgh. "
                 "Alexander Graham Bell was born in London.")
        for evidence in (evid1, evid2):
            self.assertEqual(
                self._label("BIRTHPLACE", "Edinburgh", evidence),
                "SUPPORTS",
            )

    def test_explicit_birthplace_denial_still_prioritized(self):
        self.assertEqual(
            self._label(
                "BIRTHPLACE",
                "Edinburgh",
                "Alexander Graham Bell was not born in Edinburgh. "
                "Alexander Graham Bell was born in Edinburgh.",
            ),
            "CONTRADICTS",
        )

    def test_claim_confidence_not_1_0_on_weak_single_support(self):
        """A single, low-strength SUPPORTS must not imply perfect confidence."""
        verdict = aggregate_claim_verdict([
            {"evidence_label": "SUPPORTS", "evidence_score": 0.2},
        ])
        self.assertEqual(verdict["verdict"], "TRUE")
        self.assertLess(verdict["confidence"], 1.0)
        self.assertAlmostEqual(verdict["confidence"], 0.2, places=4)

    def test_claim_confidence_is_mean_of_unopposed_deciding_evidence(self):
        verdict = aggregate_claim_verdict([
            {"evidence_label": "SUPPORTS", "evidence_score": 0.64},
            {"evidence_label": "SUPPORTS", "evidence_score": 0.58},
        ])
        self.assertEqual(verdict["verdict"], "TRUE")
        self.assertAlmostEqual(verdict["confidence"], 0.61, places=4)

    def test_claim_contradiction_confidence_not_1_0(self):
        verdict = aggregate_claim_verdict([
            {"evidence_label": "CONTRADICTS", "evidence_score": 0.3},
            {"evidence_label": "CONTRADICTS", "evidence_score": 0.3},
        ])
        self.assertEqual(verdict["verdict"], "FALSE")
        self.assertAlmostEqual(verdict["confidence"], 0.3, places=4)


class BellEndToEndRetrievalTests(unittest.TestCase):
    @patch("backend.web_retrieval.search_web_query")
    def test_bell_claims_verify_from_bbc_style_snippets(self, mocked_query):
        birth_claim = "Alexander Graham Bell was born in Edinburgh, Scotland."
        date_claim = "Alexander Graham Bell was born on March 3, 1847."

        def provider(query, claim="", analysis=None):
            snippet = (
                "Alexander Graham Bell was born on 3 March 1847 in Edinburgh, Scotland."
                if claim == date_claim
                else "Alexander Graham Bell was born on 3 March 1847 in Edinburgh."
            )
            return {
                "results": [{
                    "title": "Alexander Graham Bell - BBC History",
                    "url": "https://www.bbc.co.uk/history/bell",
                    "source": "bbc.co.uk",
                    "snippet": snippet,
                    "text": snippet,
                    "search_provider": "tavily",
                    "tavily_score": 0.9,
                    "source_quality": 1.0,
                    "source_quality_tier": "VERY_HIGH",
                }],
                "error": None,
                "retrieval_status": "SUCCESS",
                "retrieval_telemetry": {"providers_with_results": ["tavily"]},
            }

        mocked_query.side_effect = provider
        with patch("backend.web_retrieval.MAX_QUERIES", 1), patch(
            "backend.web_retrieval.WEB_REQUEST_DELAY", 0
        ), contextlib.redirect_stdout(io.StringIO()):
            results = search_claims([birth_claim, date_claim])

        self.assertEqual(
            [item["verdict"]["verdict"] for item in results],
            ["TRUE", "TRUE"],
        )
        for item in results:
            supporting = [r for r in item["results"] if r["evidence_label"] == "SUPPORTS"]
            self.assertTrue(supporting)
            self.assertFalse([r for r in item["results"] if r["evidence_label"] == "CONTRADICTS"])


class ScoreDisplayContractTests(unittest.TestCase):
    def verification(self, *verdicts, confidence=0.9, coverage=1.0):
        claims = [
            {"claim": f"Claim {index}", "verdict": value,
             "confidence": (confidence if value != "UNCERTAIN" else 0.0),
             "evidence": [{}]}
            for index, value in enumerate(verdicts, start=1)
        ]
        return {
            "claims": claims,
            "overall": {"evidence_coverage": coverage, "verdict": "MODERATE_CREDIBILITY"},
            "verified_response": "Verified answer",
        }

    def test_bell_shape_one_true_one_uncertain_scores_56(self):
        """The exact Bell 1 TRUE + 1 UNCERTAIN run must keep scoring 56 (not 100)."""
        score = score_verified_answer(
            self.verification("TRUE", "UNCERTAIN", confidence=1.0, coverage=0.5)
        )
        self.assertEqual(score["overall_score"], 56.0)
        self.assertEqual(score["true_claims"], 1)
        self.assertEqual(score["uncertain_claims"], 1)
        # The frontend reads overall_score directly and renders it as an integer %.
        self.assertEqual(f"{round(score['overall_score'])}%", "56%")

    def test_fully_supported_answer_renders_one_hundred_percent(self):
        score = score_verified_answer(
            self.verification("TRUE", "TRUE", confidence=1.0, coverage=1.0)
        )
        self.assertEqual(score["overall_score"], 100.0)
        self.assertEqual(f"{round(score['overall_score'])}%", "100%")

    def test_ranking_score_equals_model_overall_score(self):
        """The score shown in the ranking is the same number the frontend displays."""
        class FakeVerifier:
            def __init__(self, verification):
                self.verification = verification

            def verify(self, answer):
                return self.verification

        orchestrator = ModelComparisonOrchestrator(
            FakeVerifier(self.verification("TRUE", "UNCERTAIN", confidence=1.0, coverage=0.5)),
            [ModelDefinition("gpt", "GPT", lambda question: "answer")],
        )
        output = orchestrator.compare("Where was Alexander Graham Bell born?")
        model = output["models"][0]
        self.assertEqual(output["ranking"][0]["score"], model["overall_score"])
        self.assertEqual(output["best_result"]["overall_score"], model["overall_score"])
        self.assertTrue(0.0 <= model["overall_score"] <= 100.0)


if __name__ == "__main__":
    unittest.main()