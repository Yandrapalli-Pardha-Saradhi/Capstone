import unittest

from backend.claim_analyzer import analyze_claim, ascii_compatibility_fold
from backend.web_retrieval import (
    _normalize_entity_phrase,
    _normalize_value,
    _relation_evidence_label,
)


class AsciiCompatibilityFoldTests(unittest.TestCase):
    """Only characters with a pure-ASCII spelling are rewritten.

    ``H\u2082O`` must become ``H2O`` because every analyzer pattern uses
    ASCII-only character classes, but characters without an ASCII spelling
    must survive untouched so existing matching behaviour cannot change.
    """

    def test_subscripts_and_superscripts_fold_to_ascii(self):
        self.assertEqual(ascii_compatibility_fold("H\u2082O"), "H2O")
        self.assertEqual(ascii_compatibility_fold("CO\u2082"), "CO2")
        self.assertEqual(ascii_compatibility_fold("m\u00b2"), "m2")
        self.assertEqual(ascii_compatibility_fold("x\u00b3"), "x3")

    def test_fullwidth_forms_fold_to_ascii(self):
        self.assertEqual(ascii_compatibility_fold("\uff28\uff4f"), "Ho")

    def test_characters_without_ascii_spelling_are_preserved(self):
        self.assertEqual(ascii_compatibility_fold("M\u00fcller"), "M\u00fcller")
        self.assertEqual(ascii_compatibility_fold("100\u00b0C"), "100\u00b0C")
        self.assertEqual(ascii_compatibility_fold("\u00bd"), "\u00bd")
        self.assertEqual(ascii_compatibility_fold("Caf\u00e9"), "Caf\u00e9")

    def test_ascii_input_is_returned_unchanged(self):
        for text in ("", "Water is H2O.", "U.S. Patent 174,465"):
            self.assertIs(ascii_compatibility_fold(text), text)

    def test_fold_is_idempotent(self):
        for text in ("H\u2082O", "M\u00fcller 100\u00b0C", "plain"):
            folded = ascii_compatibility_fold(text)
            self.assertEqual(ascii_compatibility_fold(folded), folded)


class SubscriptClaimAnalysisTests(unittest.TestCase):
    """Regression for the false UNCERTAIN seen on FE-03.

    An empty object caps a GENERAL claim at CONTEXT no matter how strong the
    evidence is, so losing the subscript while parsing the claim quietly made
    correct chemistry answers unverifiable.
    """

    def test_subscript_is_captured_as_the_claim_object(self):
        analysis = analyze_claim("Carbon dioxide is CO\u2082.")
        self.assertEqual(analysis.object, "CO2")

    def test_unicode_and_ascii_spellings_analyse_identically(self):
        pairs = [
            ("Carbon dioxide is CO\u2082.", "Carbon dioxide is CO2."),
            ("Water is H\u2082O.", "Water is H2O."),
        ]
        for unicode_claim, ascii_claim in pairs:
            unicode_analysis = analyze_claim(unicode_claim)
            ascii_analysis = analyze_claim(ascii_claim)
            self.assertEqual(
                unicode_analysis.object,
                ascii_analysis.object,
                msg="subscript lost while parsing %r" % unicode_claim,
            )
            self.assertEqual(unicode_analysis.claim_type, ascii_analysis.claim_type)

    def test_verbatim_claim_text_is_still_reported(self):
        analysis = analyze_claim("Carbon dioxide is CO\u2082.")
        self.assertEqual(analysis.claim, "Carbon dioxide is CO\u2082.")


class SubscriptEvidenceMatchingTests(unittest.TestCase):
    """The claim value and the evidence must be compared in the same script."""

    def test_entity_phrase_keeps_subscripted_formula(self):
        self.assertEqual(_normalize_entity_phrase("H\u2082O"), "h2o")
        self.assertEqual(_normalize_entity_phrase("CO\u2082"), "co2")

    def test_value_normalization_folds_both_sides(self):
        self.assertEqual(_normalize_value("H\u2082O"), _normalize_value("H2O"))
        self.assertEqual(
            _normalize_value("the formula is H\u2082O"),
            _normalize_value("the formula is H2O"),
        )

    def test_degree_sign_is_not_folded_into_a_digit(self):
        self.assertEqual(_normalize_value("100\u00b0C"), "100\u00b0c")

    def test_subscript_and_ascii_claims_reach_the_same_label(self):
        evidence = "Carbon dioxide (CO2) is a chemical compound."
        labels = []
        for claim in ("Carbon dioxide is CO\u2082.", "Carbon dioxide is CO2."):
            analysis = analyze_claim(claim)
            labels.append(
                _relation_evidence_label(
                    analysis.claim_type,
                    analysis.subject,
                    analysis.relation,
                    analysis.object,
                    evidence,
                    source_title="Carbon dioxide - Wikipedia",
                )
            )
        self.assertEqual(labels[0], labels[1])
        self.assertEqual(labels[0], "SUPPORTS")


if __name__ == "__main__":
    unittest.main()
