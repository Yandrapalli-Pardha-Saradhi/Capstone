import asyncio
import unittest
from unittest.mock import patch

from backend.verification.claim_extractor import ClaimExtractor
from backend.verification.response_verifier import ResponseVerifier


def result(claim, verdict, label="SUPPORTS"):
    return {
        "claim": claim,
        "results": [{
            "title": "Example source",
            "url": "https://example.org/source",
            "source": "example.org",
            "source_quality": 0.8,
            "source_quality_tier": "HIGH",
            "evidence_label": label,
            "evidence_basis": "Direct evidence.",
            "evidence_score": 0.8,
        }],
        "verdict": {
            "verdict": verdict,
            "confidence": 0.9 if verdict != "UNCERTAIN" else 0.0,
            "supporting_sources": 1 if verdict == "TRUE" else 0,
            "contradicting_sources": 1 if verdict == "FALSE" else 0,
        },
        "retrieval_status": "SUCCESS",
        "retrieval_telemetry": {"providers_with_results": ["tavily"]},
        "queries": [claim],
        "errors": [],
    }


class ClaimExtractorTests(unittest.TestCase):
    def test_fallback_extracts_multiple_facts_and_resolves_pronoun(self):
        extractor = ClaimExtractor(None)
        claims = extractor.extract_claims(
            "Alexander Graham Bell was born in Scotland in 1847. "
            "He founded the Bell Telephone Company in 1877."
        )
        self.assertIn("Alexander Graham Bell was born in Scotland.", claims)
        self.assertIn("Alexander Graham Bell was born in 1847.", claims)
        self.assertIn("Alexander Graham Bell founded the Bell Telephone Company in 1877.", claims)

    def test_fallback_ignores_opinions_and_questions(self):
        claims = ClaimExtractor(None).extract_claims(
            "I think this is excellent. Is this accurate?"
        )
        self.assertEqual(claims, [])

    def test_fallback_splits_two_independent_facts(self):
        claims = ClaimExtractor(None).extract_claims(
            "The Earth is approximately spherical and water boils at 100 degrees Celsius at standard atmospheric pressure."
        )
        self.assertEqual(len(claims), 2)
        self.assertIn("The Earth is approximately spherical.", claims)

    def test_fallback_keeps_sentence_continuation_after_and_as_one_claim(self):
        sentence = (
            "Sunlight always shines on half of the Moon \u2013 just like a ball in a "
            "flashlight, one side is lit and the other is in darkness."
        )
        self.assertEqual(ClaimExtractor(None).extract_claims(sentence), [sentence])

    def test_fallback_splits_compound_with_distinct_subjects(self):
        claims = ClaimExtractor(None).extract_claims(
            "The Moon has phases and the Earth orbits the Sun."
        )
        self.assertEqual(claims, [
            "The Moon has phases.",
            "the Earth orbits the Sun.",
        ])

    def test_fallback_keeps_subordinate_while_clause_whole(self):
        sentence = "The Moon orbits Earth while Earth and the Moon orbit the Sun."
        self.assertEqual(ClaimExtractor(None).extract_claims(sentence), [sentence])

    def test_fallback_splits_birthplace_and_birthdate_into_atomic_claims(self):
        claims = ClaimExtractor(None).extract_claims(
            "Alexander Graham Bell was born in Edinburgh, Scotland, on March 3, 1847."
        )
        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born on March 3, 1847.",
        ])

    def test_fallback_splits_day_first_date_without_comma(self):
        claims = ClaimExtractor(None).extract_claims(
            "Alexander Graham Bell was born in Edinburgh, Scotland on 3 March 1847."
        )
        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born on 3 March 1847.",
        ])

    def test_fallback_splits_date_before_place_form(self):
        claims = ClaimExtractor(None).extract_claims(
            "Alexander Graham Bell was born on March 3, 1847, in Edinburgh, Scotland."
        )
        self.assertEqual(claims, [
            "Alexander Graham Bell was born on March 3, 1847.",
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
        ])

    def test_fallback_keeps_simple_birthplace_as_one_claim(self):
        claims = ClaimExtractor(None).extract_claims(
            "Alexander Graham Bell was born in Edinburgh, Scotland."
        )
        self.assertEqual(claims, ["Alexander Graham Bell was born in Edinburgh, Scotland."])

    def test_fallback_keeps_simple_birthdate_as_one_claim(self):
        claims = ClaimExtractor(None).extract_claims(
            "Alexander Graham Bell was born on March 3, 1847."
        )
        self.assertEqual(claims, ["Alexander Graham Bell was born on March 3, 1847."])

    def test_fallback_does_not_split_death_in_birth_sentence(self):
        claims = ClaimExtractor(None).extract_claims(
            "Alexander Graham Bell was born in Edinburgh and died in London on August 2, 1922."
        )
        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh and died in London on August 2, 1922.",
        ])

    def test_fallback_splits_birthplace_date_and_trailing_location_detail(self):
        claims = ClaimExtractor(None).extract_claims(
            "Alexander Graham Bell was born in Edinburgh, Scotland (United Kingdom) "
            "on March 3 1847, in a family home on the city Royal Mile in the Old Town."
        )
        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland (United Kingdom).",
            "Alexander Graham Bell was born on March 3 1847.",
            "Alexander Graham Bell was born in a family home on the city Royal Mile in the Old Town.",
        ])

    def test_fallback_splits_birthplace_and_birthdate_with_trailing_parenthetical(self):
        """Birth sentence with parenthetical address detail splits into birthplace and birthdate."""
        claims = ClaimExtractor(None).extract_claims(
            "Alexander Graham Bell was born in Edinburgh, Scotland, on March 3, 1847 (at 16 South Charlotte Street)."
        )
        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born on March 3, 1847.",
        ])

    def test_fallback_splits_parenthetical_country_date_without_comma(self):
        claims = ClaimExtractor(None).extract_claims(
            "Alexander Graham Bell was born in Edinburgh, Scotland (United Kingdom) on March 3 1847."
        )
        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland (United Kingdom).",
            "Alexander Graham Bell was born on March 3 1847.",
        ])

    def test_fallback_does_not_split_trailing_detail_with_later_life_verb(self):
        sentence = (
            "Alexander Graham Bell was born in Edinburgh, Scotland on March 3 1847, "
            "in a school where he later studied."
        )
        self.assertEqual(ClaimExtractor(None).extract_claims(sentence), [sentence])

    def test_fallback_keeps_normal_sentence_as_one_claim(self):
        sentence = "Alexander Graham Bell invented the telephone in 1876."
        self.assertEqual(ClaimExtractor(None).extract_claims(sentence), [sentence])

    def test_fallback_birth_detail_claims_are_traceable(self):
        response = (
            "Alexander Graham Bell was born in Edinburgh, Scotland (United Kingdom) "
            "on March 3 1847, in a family home on the city Royal Mile in the Old Town."
        )
        extractor = ClaimExtractor(None)
        claims = extractor.extract_claims(response)
        candidates = extractor._fallback_extract(response)
        for claim in claims:
            self.assertTrue(
                extractor._claim_is_traceable_to_response(claim, response, candidates),
                f"Claim not traceable: {claim}",
            )

    def test_fallback_deduplicates_combined_and_atomic_birth_claims(self):
        claims = ClaimExtractor(None).extract_claims(
            "Alexander Graham Bell was born in Edinburgh, Scotland, on March 3, 1847. "
            "He was born in Edinburgh, Scotland. He was born on March 3, 1847."
        )
        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born on March 3, 1847.",
        ])

    def test_fallback_preserves_patent_claim_with_us_initialism(self):
        claim = "Alexander Graham Bell was granted U.S. Patent 174,465 for the telephone on March 7, 1876."
        self.assertEqual(ClaimExtractor(None).extract_claims(claim), [claim])

    def test_fallback_normalizes_markdown_bullets_and_patent_number_abbreviation(self):
        response = (
            "* **Birthplace:** Alexander Graham Bell was born in **Edinburgh, Scotland**.\n"
            "* **Telephone Patent:** He was granted his patent for the telephone "
            "(U.S. Patent No. 174,465) on March 7, 1876."
        )
        claims = ClaimExtractor(None).extract_claims(response)
        self.assertEqual(len(claims), 2)
        self.assertEqual(claims[0], "Alexander Graham Bell was born in Edinburgh, Scotland.")
        self.assertIn("Alexander Graham Bell was granted his patent", claims[1])
        self.assertIn("174,465", claims[1])

    def test_fallback_preserves_abbreviated_month_date_with_place(self):
        """'born Mar. 3, 1847, in Edinburgh' must not truncate the sentence at
        'Mar.' (audit K). The full place and date must survive as one claim."""
        claims = ClaimExtractor(None).extract_claims(
            "Alexander Graham Bell was born Mar. 3, 1847, in Edinburgh."
        )
        self.assertEqual(claims, [
            "Alexander Graham Bell was born Mar. 3, 1847, in Edinburgh.",
        ])

    def test_fallback_ignores_interrogative_heading(self):
        """A heading phrased as a question but ending in '.' is not a
        verifiable standalone claim (audit G)."""
        claims = ClaimExtractor(None).extract_claims(
            "Why the cycle is approximately 29.5 days, not 27.3 days."
        )
        self.assertEqual(claims, [])

    def test_fallback_ignores_markdown_heading(self):
        """A '#' markdown heading with a title case is not an independently
        verifiable factual claim."""
        claims = ClaimExtractor(None).extract_claims(
            "## Why the cycle is approximately 29.5 days, not 27.3 days."
        )
        self.assertEqual(claims, [])

    def test_fallback_ignores_table_rows(self):
        """Markdown table rows and header separators are presentational and
        must not become claims (audit H)."""
        claims = ClaimExtractor(None).extract_claims(
            "| Element | What it is | Why it matters |"
        )
        self.assertEqual(claims, [])

    def test_fallback_keeps_real_content_after_a_heading(self):
        """Filtering presentational headings must not drop genuine facts."""
        claims = ClaimExtractor(None).extract_claims(
            "## Why the cycle is 29.5 days\n"
            "The Moon orbits the Earth roughly every 29.5 days."
        )
        self.assertIn("The Moon orbits the Earth roughly every 29.5 days.", claims)

    def test_fallback_filters_long_conversational_colon_lead_in(self):
        """Conversational lead-ins ending in ':' are filtered even when longer than 80 chars."""
        response = (
            "Here is the breakdown of who invented the telephone and the controversy surrounding it:\n"
            "Alexander Graham Bell invented the telephone."
        )
        claims = ClaimExtractor(None).extract_claims(response)
        self.assertEqual(claims, ["Alexander Graham Bell invented the telephone."])

    def test_fallback_filters_transitional_colon_sentence_and_normalizes_colon_dot(self):
        """Transitional sentences ending in ':' are filtered, and ':.' artifacts are normalized."""
        response = (
            "However, the history is a bit more complex, and several other inventors made crucial contributions around the same time:\n"
            "Alexander Graham Bell invented the telephone:."
        )
        claims = ClaimExtractor(None).extract_claims(response)
        self.assertEqual(claims, ["Alexander Graham Bell invented the telephone."])


class ClaimTraceabilityTests(unittest.TestCase):
    """Regression tests for the claim-contamination invariant.

    Every final claim must be traceable to the original model answer.
    Evidence, source material, Gemini's parametric knowledge, or any other
    external information must NEVER create a new claim.
    """

    def _mock_gemini(self, claims):
        """Create a fake Gemini client that returns the given claims."""
        class FakeResponse:
            text = '{"claims": ' + __import__("json").dumps(claims) + '}'

        class FakeClient:
            def __init__(self, response):
                self._response = response

            def generate_content(self, **kwargs):
                return self._response

        return FakeClient(FakeResponse())

    def test_gemini_hallucinated_bell_claim_is_rejected(self):
        """TEST 1: Gemini hallucinated Bell claims must be rejected."""
        response_text = (
            "Alexander Graham Bell was born in Edinburgh, Scotland, on March 3, 1847."
        )
        fake_client = self._mock_gemini([
            "Alexander Graham Bell was born on March 3, 1847.",
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born at 22 South Charlotte Street.",
            "22 South Charlotte Street is located in what is now Edinburgh's historic Old Town.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertIn("Alexander Graham Bell was born on March 3, 1847.", claims)
        self.assertIn("Alexander Graham Bell was born in Edinburgh, Scotland.", claims)
        self.assertNotIn(
            "Alexander Graham Bell was born at 22 South Charlotte Street.", claims
        )
        self.assertNotIn(
            "22 South Charlotte Street is located in what is now Edinburgh's historic Old Town.",
            claims,
        )

    def test_evidence_cannot_create_claims(self):
        """TEST 2: Evidence mentioning an address must not create a new claim."""
        response_text = "Alexander Graham Bell was born in Edinburgh, Scotland."
        fake_client = self._mock_gemini([
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born at 16 South Charlotte Street.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
        ])
        self.assertNotIn(
            "Alexander Graham Bell was born at 16 South Charlotte Street.", claims
        )

    def test_atomic_birth_splitting_still_works(self):
        """TEST 3: Atomic birth splitting must still produce two claims."""
        response_text = (
            "Alexander Graham Bell was born in Edinburgh, Scotland, on March 3, 1847."
        )
        fake_client = self._mock_gemini([
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born on March 3, 1847.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born on March 3, 1847.",
        ])
        self.assertNotIn(
            "Alexander Graham Bell was born at 22 South Charlotte Street.", claims
        )

    def test_genuine_multi_claim_response_retained(self):
        """TEST 4: Genuine multi-claim responses must be fully retained."""
        response_text = (
            "Alexander Graham Bell was born in Edinburgh, Scotland, on March 3, 1847. "
            "He invented the telephone."
        )
        fake_client = self._mock_gemini([
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born on March 3, 1847.",
            "Alexander Graham Bell invented the telephone.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertIn("Alexander Graham Bell was born in Edinburgh, Scotland.", claims)
        self.assertIn("Alexander Graham Bell was born on March 3, 1847.", claims)
        self.assertIn("Alexander Graham Bell invented the telephone.", claims)
        # No unrelated Bell biography facts
        self.assertNotIn(
            "Alexander Graham Bell was born at 22 South Charlotte Street.", claims
        )

    def test_hallucinated_numeric_value_rejected(self):
        """TEST 5: Hallucinated numeric value must be rejected."""
        response_text = "The Eiffel Tower is in Paris."
        fake_client = self._mock_gemini([
            "The Eiffel Tower is in Paris.",
            "The Eiffel Tower is 330 meters tall.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertEqual(claims, ["The Eiffel Tower is in Paris."])
        self.assertNotIn("The Eiffel Tower is 330 meters tall.", claims)

    def test_hallucinated_location_rejected(self):
        """TEST 6: Hallucinated location must be rejected."""
        response_text = "Marie Curie was born in Warsaw."
        fake_client = self._mock_gemini([
            "Marie Curie was born in Warsaw.",
            "Marie Curie studied in Paris.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertEqual(claims, ["Marie Curie was born in Warsaw."])
        self.assertNotIn("Marie Curie studied in Paris.", claims)

    def test_hallucinated_date_rejected(self):
        """TEST 7: Hallucinated date must be rejected."""
        response_text = "World War II ended in 1945."
        fake_client = self._mock_gemini([
            "World War II ended in 1945.",
            "World War II began in 1939.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertEqual(claims, ["World War II ended in 1945."])
        self.assertNotIn("World War II began in 1939.", claims)

    def test_fallback_used_when_gemini_fails(self):
        """TEST 8: Fallback must produce valid claims when Gemini fails."""
        class FailingClient:
            def generate_content(self, **kwargs):
                raise RuntimeError("Gemini unavailable")

        extractor = ClaimExtractor(FailingClient(), model="fake-model")
        claims = extractor.extract_claims(
            "Alexander Graham Bell was born in Edinburgh, Scotland, on March 3, 1847."
        )
        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born on March 3, 1847.",
        ])

    def test_fallback_used_when_gemini_returns_malformed_json(self):
        """TEST 8b: Fallback must produce valid claims when Gemini returns malformed JSON."""
        class MalformedClient:
            def generate_content(self, **kwargs):
                class BadResponse:
                    text = "not valid json"
                return BadResponse()

        extractor = ClaimExtractor(MalformedClient(), model="fake-model")
        claims = extractor.extract_claims(
            "Alexander Graham Bell was born in Edinburgh, Scotland, on March 3, 1847."
        )
        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born on March 3, 1847.",
        ])

    def test_fallback_used_when_all_gemini_claims_rejected(self):
        """TEST 8c: Fallback must produce valid claims when all Gemini claims are rejected."""
        response_text = "Alexander Graham Bell was born in Edinburgh, Scotland, on March 3, 1847."
        fake_client = self._mock_gemini([
            "Alexander Graham Bell was born at 22 South Charlotte Street.",
            "22 South Charlotte Street is located in Edinburgh's Old Town.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        # All Gemini claims rejected -> fallback produces valid claims
        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born on March 3, 1847.",
        ])

    def test_no_evidence_contamination(self):
        """TEST 9: Evidence containing facts not in the answer must not create claims."""
        response_text = "Alexander Graham Bell was born in Edinburgh, Scotland."
        fake_client = self._mock_gemini([
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Bell's birthplace was 16 South Charlotte Street.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        # The address must NOT become a new claim
        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
        ])
        self.assertNotIn(
            "Bell's birthplace was 16 South Charlotte Street.", claims
        )

    def test_predicate_flip_rejected(self):
        """TEST 1: Changing 'was born' -> 'died' (same values) must be rejected."""
        response_text = "Alexander Graham Bell was born in Edinburgh on March 3, 1847."
        fake_client = self._mock_gemini([
            "Alexander Graham Bell died in Edinburgh on March 3, 1847.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertNotIn(
            "Alexander Graham Bell died in Edinburgh on March 3, 1847.", claims
        )
        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh.",
            "Alexander Graham Bell was born on March 3, 1847.",
        ])

    def test_relation_flip_rejected(self):
        """TEST 2: Changing 'was born' -> 'lived' must be rejected."""
        response_text = "Alexander Graham Bell was born in Edinburgh on March 3, 1847."
        fake_client = self._mock_gemini([
            "Alexander Graham Bell lived in Edinburgh on March 3, 1847.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertNotIn(
            "Alexander Graham Bell lived in Edinburgh on March 3, 1847.", claims
        )
        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh.",
            "Alexander Graham Bell was born on March 3, 1847.",
        ])

    def test_polarity_flip_rejected(self):
        """TEST 3: Positive assertion from a negated response must be rejected."""
        response_text = "The Moon does not produce its own light."
        fake_client = self._mock_gemini([
            "The Moon produces its own light.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertNotIn("The Moon produces its own light.", claims)

    def test_subject_relationship_change_rejected(self):
        """TEST 4: Changing the subject ('Bell' -> 'Bell's father') must be rejected."""
        response_text = "Bell was born in Edinburgh."
        fake_client = self._mock_gemini([
            "Bell's father was born in Edinburgh.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertNotIn("Bell's father was born in Edinburgh.", claims)
        self.assertEqual(claims, ["Bell was born in Edinburgh."])

    def test_new_relationship_with_existing_values_rejected(self):
        """TEST 5: A new relationship ('moved to') reusing existing values must be rejected."""
        response_text = "Bell was born in Edinburgh on March 3, 1847."
        fake_client = self._mock_gemini([
            "Bell moved to Edinburgh on March 3, 1847.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertNotIn("Bell moved to Edinburgh on March 3, 1847.", claims)
        self.assertEqual(claims, [
            "Bell was born in Edinburgh.",
            "Bell was born on March 3, 1847.",
        ])

    def test_existing_atomic_decomposition_accepted(self):
        """TEST 6: Atomic birth decomposition from the deterministic baseline is accepted."""
        response_text = (
            "Alexander Graham Bell was born in Edinburgh, Scotland, on March 3, 1847."
        )
        fake_client = self._mock_gemini([
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born on March 3, 1847.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born on March 3, 1847.",
        ])

    def test_existing_bell_contamination_rejected(self):
        """TEST 7: The original 22 South Charlotte / Old Town contamination is rejected."""
        response_text = (
            "Alexander Graham Bell was born in Edinburgh, Scotland, on March 3, 1847."
        )
        fake_client = self._mock_gemini([
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born on March 3, 1847.",
            "Alexander Graham Bell was born at 22 South Charlotte Street.",
            "22 South Charlotte Street is located in what is now Edinburgh's historic Old Town.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Alexander Graham Bell was born on March 3, 1847.",
        ])
        self.assertNotIn(
            "Alexander Graham Bell was born at 22 South Charlotte Street.", claims
        )
        self.assertNotIn(
            "22 South Charlotte Street is located in what is now Edinburgh's historic Old Town.",
            claims,
        )

    def test_evidence_address_does_not_create_claim(self):
        """TEST 8: Evidence mentioning an address must never surface as a claim."""
        response_text = "Alexander Graham Bell was born in Edinburgh, Scotland."
        fake_client = self._mock_gemini([
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "Bell's birthplace was 16 South Charlotte Street.",
        ])
        extractor = ClaimExtractor(fake_client, model="fake-model")
        claims = extractor.extract_claims(response_text)

        self.assertEqual(claims, [
            "Alexander Graham Bell was born in Edinburgh, Scotland.",
        ])
        self.assertNotIn(
            "Bell's birthplace was 16 South Charlotte Street.", claims
        )


class ResponseVerifierTests(unittest.TestCase):
    def setUp(self):
        self.verifier = ResponseVerifier(ClaimExtractor(None))

    @patch("backend.verification.response_verifier.search_claims")
    def test_structured_results_and_overall_credibility(self, mocked_search):
        supported = result("A fact is true.", "TRUE")
        supported["results"].append({
            **supported["results"][0], "title": "Second source", "url": "https://example.org/second",
        })
        mocked_search.return_value = [
            supported,
            result("A fact is false.", "FALSE", "CONTRADICTS"),
        ]
        output = self.verifier.verify("A fact is true. A fact is false.")
        self.assertEqual([item["claim_id"] for item in output["claims"]], ["claim_1", "claim_2"])
        self.assertEqual(output["claims"][1]["verdict"], "FALSE")
        self.assertEqual(output["claims"][1]["contradicting_sources"][0]["title"], "Example source")
        self.assertEqual(len(output["claims"][0]["supporting_sources"]), 2)
        self.assertEqual(output["overall"]["total_claims"], 2)
        self.assertIn("[FALSE]", output["verified_response"])

    @patch("backend.verification.response_verifier.search_claims")
    def test_uncertain_and_no_evidence_are_preserved(self, mocked_search):
        mocked_search.return_value = [{
            "claim": "The subject has an obscure attribute.",
            "results": [],
            "verdict": {"verdict": "UNCERTAIN", "confidence": 0.0},
            "retrieval_status": "NO_RESULTS",
            "retrieval_telemetry": {}, "queries": [], "errors": ["No search results returned."],
        }]
        output = self.verifier.verify("The subject has an obscure attribute.")
        self.assertEqual(output["claims"][0]["verdict"], "UNCERTAIN")
        self.assertEqual(output["claims"][0]["evidence"], [])
        self.assertEqual(output["overall"]["credibility_score"], None)

    def test_empty_and_long_responses_are_rejected(self):
        with self.assertRaises(ValueError):
            self.verifier.verify(" ")
        with self.assertRaises(ValueError):
            self.verifier.verify("x" * 12001)

    @patch("backend.verification.response_verifier.search_claims")
    def test_existing_web_result_fields_reach_api_claim(self, mocked_search):
        mocked_search.return_value = [result("Alexander Graham Bell was born in Scotland.", "TRUE")]
        output = self.verifier.verify("Alexander Graham Bell was born in Scotland.")
        claim = output["claims"][0]
        self.assertEqual(claim["verdict"], "TRUE")
        self.assertEqual(claim["confidence"], 0.9)
        self.assertEqual(claim["supporting_sources"][0]["evidence_label"], "SUPPORTS")
        self.assertEqual(claim["evidence"][0]["evidence_score"], 0.8)


class ApiValidationTests(unittest.TestCase):
    def test_endpoint_validation_and_success_without_network(self):
        from backend import main

        async def run():
            with patch.object(main.response_verifier, "verify", return_value={"claims": [], "overall": {}}):
                return await main.verify_response(main.VerifyRequest(response="A factual statement is here."))

        output = asyncio.run(run())
        self.assertEqual(output["claims"], [])
        self.assertEqual(main.health()["status"], "ok")
        with self.assertRaises(Exception):
            main.VerifyRequest(response="")

    def test_endpoint_converts_provider_failure_to_502(self):
        from fastapi import HTTPException
        from backend import main

        async def run():
            with patch.object(main.response_verifier, "verify", side_effect=RuntimeError("provider unavailable")):
                return await main.verify_response(main.VerifyRequest(response="A factual statement is here."))

        with self.assertRaises(HTTPException) as caught:
            asyncio.run(run())
        self.assertEqual(caught.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()
