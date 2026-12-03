"""Unit tests for deterministic claim alignment (evaluate.claim_matcher).

All inputs are fixed fixtures: no LLM judge, no network.
"""
import unittest

from evaluate.claim_matcher import (
    AMBIGUOUS,
    MATCH,
    NO_MATCH,
    OMITTED,
    align_claims,
    claim_similarity,
    content_tokens,
    normalise_text,
)


class NormalisationTests(unittest.TestCase):
    def test_normalisation_lowercases_and_expands_negation(self):
        self.assertEqual(
            normalise_text("Everest isn't the farthest point!"),
            "everest is not the farthest point ",
        )

    def test_possessives_are_dropped(self):
        tokens = content_tokens("Everest's summit height")
        self.assertIn("everest", tokens)
        self.assertNotIn("s", tokens)

    def test_negation_words_are_stopwords_for_matching(self):
        # Matching must be negation-blind so denials align with propositions.
        self.assertNotIn("not", content_tokens("is not the farthest"))

    def test_digits_survive_as_content_tokens(self):
        tokens = content_tokens("8,848.86 metres tall")
        self.assertIn("8", tokens)
        self.assertIn("848", tokens)
        self.assertIn("86", tokens)


class SimilarityTests(unittest.TestCase):
    def test_identical_text_scores_one(self):
        self.assertAlmostEqual(
            claim_similarity("Alpha fact one.", "Alpha fact one."), 1.0
        )

    def test_unrelated_text_scores_below_threshold(self):
        self.assertLess(
            claim_similarity(
                "Completely unrelated wording here.", "Alpha fact one."
            ),
            0.5,
        )

    def test_denial_still_matches_the_proposition(self):
        score = claim_similarity(
            "Everest's summit is not the point farthest from Earth's centre.",
            "Everest's summit is the point farthest from Earth's centre.",
        )
        self.assertGreaterEqual(score, 0.5)


class AlignmentTests(unittest.TestCase):
    def test_exact_match(self):
        result = align_claims(
            [{"text": "Alpha fact one.", "label": "TRUE"}],
            [{"claim_id": "C1", "text": "Alpha fact one.", "label": "TRUE"}],
        )
        matched = result.matched
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0].status, MATCH)
        self.assertEqual(matched[0].gt_claim_id, "C1")
        self.assertEqual(matched[0].gt_label, "TRUE")
        self.assertEqual(matched[0].predicted_label, "TRUE")

    def test_one_to_one_single_winner(self):
        # Two model claims compete for one ground-truth claim: only the best
        # is assigned; the other must NOT be mapped to a second gt claim.
        result = align_claims(
            [
                "Alpha beta gamma delta.",
                "Alpha beta gamma something else entirely.",
            ],
            [
                {"claim_id": "G1", "text": "Alpha beta gamma delta.", "label": "TRUE"},
                {"claim_id": "G2", "text": "Epsilon zeta eta theta.", "label": "FALSE"},
            ],
        )
        winner_pairs = [
            pair for pair in result.matched if pair.model_index == 0
        ]
        self.assertEqual([pair.gt_claim_id for pair in winner_pairs], ["G1"])
        # G1 appears at most once across all pairs.
        g1_pairs = [pair for pair in result.pairs if pair.gt_claim_id == "G1"]
        self.assertEqual(len(g1_pairs), 1)
        # The weaker claim asserts nothing aligned: NO_MATCH.
        self.assertEqual(
            [pair.status for pair in result.pairs if pair.model_index == 1],
            [NO_MATCH],
        )

    def test_one_model_claim_never_maps_to_two_ground_truth_claims(self):
        result = align_claims(
            ["Alpha beta gamma delta."],
            [
                {"claim_id": "G1", "text": "Alpha beta gamma delta.", "label": "TRUE"},
                {"claim_id": "G2", "text": "Alpha beta gamma delta.", "label": "FALSE"},
            ],
        )
        model_pairs = [
            pair for pair in result.pairs if pair.status in (MATCH, AMBIGUOUS)
        ]
        self.assertEqual(len(model_pairs), 1)
        # The unassigned twin is reported as omitted, not silently doubled.
        self.assertEqual(
            [pair.gt_claim_id for pair in result.omitted], ["G2"]
        )

    def test_omitted_ground_truth_claim(self):
        result = align_claims(
            ["Alpha fact one."],
            [
                {"claim_id": "C1", "text": "Alpha fact one.", "label": "TRUE"},
                {"claim_id": "C2", "text": "Zebra quota xylophone.", "label": "FALSE"},
            ],
        )
        omitted = result.omitted
        self.assertEqual(len(omitted), 1)
        self.assertEqual(omitted[0].status, OMITTED)
        self.assertEqual(omitted[0].gt_claim_id, "C2")
        self.assertIsNone(omitted[0].predicted_label)

    def test_duplicate_ground_truth_claim_is_flagged_ambiguous(self):
        result = align_claims(
            ["Alpha beta gamma delta."],
            [
                {"claim_id": "G1", "text": "Alpha beta gamma delta.", "label": "TRUE"},
                {"claim_id": "G2", "text": "Alpha beta gamma delta.", "label": "FALSE"},
            ],
        )
        self.assertEqual(len(result.ambiguous), 1)
        pair = result.ambiguous[0]
        self.assertEqual(pair.status, AMBIGUOUS)
        self.assertIn("G2", pair.alternatives)

    def test_unrelated_model_claim_is_no_match(self):
        result = align_claims(
            ["Quantum banana nephew."],
            [{"claim_id": "C1", "text": "Alpha fact one.", "label": "TRUE"}],
        )
        self.assertEqual(len(result.unmatched_model), 1)
        self.assertEqual(result.unmatched_model[0].status, NO_MATCH)
        self.assertEqual(len(result.omitted), 1)

    def test_summary_counts_every_status(self):
        result = align_claims(
            ["Alpha fact one."],
            [
                {"claim_id": "C1", "text": "Alpha fact one.", "label": "TRUE"},
                {"claim_id": "C2", "text": "Zebra quota xylophone.", "label": "FALSE"},
            ],
        )
        summary = result.summary()
        self.assertEqual(summary["gt_claims"], 2)
        self.assertEqual(summary["matched"], 1)
        self.assertEqual(summary["omitted"], 1)
        self.assertEqual(summary["no_match"], 0)
        self.assertAlmostEqual(summary["match_rate"], 0.5)

