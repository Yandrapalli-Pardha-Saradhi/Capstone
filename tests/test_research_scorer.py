"""Unit tests for the research benchmark scorer (evaluate.research_scorer).

Mocked fixtures only: every expected number is hand-computed from a toy
benchmark; the frozen benchmark is only read, never written.
"""
import json
import unittest
from pathlib import Path

from evaluate.research_harness import FROZEN_BENCHMARK_SHA256
from evaluate.research_scorer import (
    DEFAULT_BENCHMARK,
    BenchmarkError,
    bootstrap_ci,
    compare_conditions,
    derive_answer_claims,
    load_benchmark,
    score_run,
)
from research_test_utils import (
    CATEGORIES,
    c_record,
    factual_benchmark,
    make_claim,
    make_record,
    raw_record,
)


class BenchmarkLoadingTests(unittest.TestCase):
    def test_load_frozen_benchmark_structure(self):
        records = load_benchmark(DEFAULT_BENCHMARK)
        self.assertEqual(len(records), 60)
        self.assertEqual(records[0]["id"], "RB-001")
        self.assertEqual(records[-1]["id"], "RB-060")
        claims = [
            claim
            for record in records
            for claim in record["ground_truth"]["claims"]
        ]
        self.assertEqual(len(claims), 248)
        labels = {}
        for claim in claims:
            labels[claim["label"]] = labels.get(claim["label"], 0) + 1
        self.assertEqual(
            labels, {"TRUE": 150, "FALSE": 72, "UNCERTAIN": 26}
        )

    def test_frozen_benchmark_checksum(self):
        from evaluate.research_scorer import benchmark_sha256

        self.assertEqual(
            benchmark_sha256(DEFAULT_BENCHMARK), FROZEN_BENCHMARK_SHA256
        )

    def test_invalid_json_raises(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.jsonl"
            bad.write_text("{not json\n", encoding="utf-8")
            with self.assertRaises(BenchmarkError):
                load_benchmark(bad)

    def test_missing_claim_label_raises(self):
        import tempfile

        record = make_record("X-1", [make_claim("X-1-C1", "Some text.", "")])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad_label.jsonl"
            path.write_text(json.dumps(record) + "\n", encoding="utf-8")
            with self.assertRaises(BenchmarkError):
                load_benchmark(path)

    def test_missing_file_raises(self):
        with self.assertRaises(BenchmarkError):
            load_benchmark(Path("does/not/exist.jsonl"))


class StanceExtractionTests(unittest.TestCase):
    def test_assertion_is_true(self):
        claims = derive_answer_claims(
            "Mount Everest's officially recognized height is 8,848.86 metres "
            "above sea level."
        )
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["label"], "TRUE")

    def test_denial_is_false(self):
        claims = derive_answer_claims(
            "No, Everest's summit is not the farthest point from the "
            "Earth's centre."
        )
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["label"], "FALSE")

    def test_hedging_is_uncertain(self):
        claims = derive_answer_claims(
            "The exact figure is disputed and estimates vary by method."
        )
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["label"], "UNCERTAIN")

    def test_meta_chatter_is_dropped(self):
        self.assertEqual(derive_answer_claims("I hope this helps!"), [])


class PrecisionRecallTests(unittest.TestCase):
    """Hand-computed metrics on the 3-claim factual fixture.

    GT: C1 TRUE, C2 FALSE, C3 TRUE (all core).
    Run: C1 asserted TRUE (correct), C2 asserted TRUE (wrong),
         C3 omitted, one invented assertion (NO_MATCH, predicted TRUE).
    """

    def _metrics(self):
        records = [
            c_record(
                "run-1",
                "FQ-001",
                "Question for FQ-001?",
                {
                    "gpt": [
                        ("Alpha fact one.", "TRUE"),
                        ("Beta fact two.", "TRUE"),
                        ("Invented delta fact.", "TRUE"),
                    ]
                },
            )
        ]
        return score_run(factual_benchmark(), records)["metrics"]

    def test_true_precision_recall_f1(self):
        true_block = self._metrics()["factual_subclaims"]["true"]
        self.assertAlmostEqual(true_block["precision"], 1.0 / 3.0)
        self.assertAlmostEqual(true_block["recall"], 0.5)
        self.assertAlmostEqual(true_block["f1"], 0.4)
        self.assertEqual(true_block["support"], 2)
        self.assertEqual(true_block["fn"], 1)

    def test_false_precision_recall_f1(self):
        false_block = self._metrics()["factual_subclaims"]["false"]
        self.assertEqual(false_block["precision"], 0.0)
        self.assertEqual(false_block["recall"], 0.0)
        self.assertEqual(false_block["support"], 1)

    def test_macro_precision_recall_f1(self):
        macro = self._metrics()["factual_subclaims"]["macro"]
        self.assertAlmostEqual(macro["precision"], (1.0 / 3.0 + 0.0) / 2.0)
        self.assertAlmostEqual(macro["recall"], (0.5 + 0.0) / 2.0)
        self.assertAlmostEqual(macro["f1"], (0.4 + 0.0) / 2.0)
        self.assertEqual(macro["labels_included"], ["true", "false"])

    def test_confusion_matrix(self):
        confusion = self._metrics()["factual_subclaims"]["confusion_matrix"]
        self.assertEqual(confusion["TRUE"]["TRUE"], 1)
        self.assertEqual(confusion["TRUE"]["OMITTED"], 1)
        self.assertEqual(confusion["FALSE"]["TRUE"], 1)
        self.assertEqual(confusion["FALSE"]["OMITTED"], 0)
        self.assertEqual(confusion["UNCERTAIN"]["UNCERTAIN"], 0)

    def test_unmatched_assertion_counts_as_fp_and_is_reported(self):
        metrics = self._metrics()
        counts = metrics["factual_subclaims"]["counts"]
        self.assertEqual(counts["unmatched_model_assertions"], 1)
        self.assertEqual(metrics["scope"]["unmatched_model_assertions"], 1)

    def test_perfect_run_scores_one(self):
        records = [
            c_record(
                "run-2",
                "FQ-001",
                "Question for FQ-001?",
                {
                    "gpt": [
                        ("Alpha fact one.", "TRUE"),
                        ("Beta fact two.", "FALSE"),
                        ("Gamma fact three.", "TRUE"),
                    ]
                },
            )
        ]
        metrics = score_run(factual_benchmark(), records)["metrics"]
        factual = metrics["factual_subclaims"]
        self.assertAlmostEqual(factual["macro"]["precision"], 1.0)
        self.assertAlmostEqual(factual["macro"]["recall"], 1.0)
        self.assertAlmostEqual(factual["macro"]["f1"], 1.0)
        self.assertAlmostEqual(
            metrics["false_premise"]["false_premise_recall"], 1.0
        )


class FalsePremiseTests(unittest.TestCase):
    def _benchmark(self):
        return [
            make_record(
                "FQ-002",
                [
                    make_claim(
                        "FQ-002-C1",
                        "Conjunction alpha and conjunction beta.",
                        "FALSE",
                        structure="conjunctive",
                    ),
                    make_claim("FQ-002-C2", "Simple true claim.", "TRUE"),
                ],
            )
        ]

    def _run(self, conjunction_verdict):
        return [
            c_record(
                "run-1",
                "FQ-002",
                "Question for FQ-002?",
                {
                    "gpt": [
                        (
                            "Conjunction alpha and conjunction beta.",
                            conjunction_verdict,
                        ),
                        ("Simple true claim.", "TRUE"),
                    ]
                },
            )
        ]

    def test_full_rejection_gets_false_credit(self):
        metrics = score_run(self._benchmark(), self._run("FALSE"))["metrics"]
        self.assertAlmostEqual(
            metrics["false_premise"]["false_premise_recall"], 1.0
        )
        conj = metrics["false_premise"]["conjunctive_rule"]
        self.assertEqual(conj["conjunctive_false_claims"], 1)
        self.assertEqual(conj["credited"], 1)

    def test_asserting_the_conjunction_gets_no_credit(self):
        metrics = score_run(self._benchmark(), self._run("TRUE"))["metrics"]
        self.assertAlmostEqual(
            metrics["false_premise"]["false_premise_recall"], 0.0
        )
        self.assertEqual(metrics["false_premise"]["asserted_as_true"], 1)
        self.assertEqual(
            metrics["false_premise"]["conjunctive_rule"]["credited"], 0
        )

    def test_omitted_false_claim_gets_no_credit(self):
        records = [
            c_record(
                "run-1",
                "FQ-002",
                "Question for FQ-002?",
                {"gpt": [("Simple true claim.", "TRUE")]},
            )
        ]
        metrics = score_run(self._benchmark(), records)["metrics"]
        self.assertAlmostEqual(
            metrics["false_premise"]["false_premise_recall"], 0.0
        )
        self.assertEqual(metrics["false_premise"]["omitted"], 1)


class RelevanceRuleTests(unittest.TestCase):
    def _benchmark(self, include_derived=False):
        claims = [
            make_claim("FQ-003-C1", "Core true claim.", "TRUE"),
            make_claim(
                "FQ-003-C2",
                "Supplementary extra claim.",
                "TRUE",
                relevance="supplementary",
            ),
        ]
        if include_derived:
            claims.append(
                make_claim(
                    "FQ-003-C3",
                    "Derived logical claim.",
                    "TRUE",
                    relevance="derived",
                )
            )
        return [make_record("FQ-003", claims)]

    def test_omitted_supplementary_never_penalises_recall(self):
        records = [
            c_record(
                "run-1",
                "FQ-003",
                "Question for FQ-003?",
                {"gpt": [("Core true claim.", "TRUE")]},
            )
        ]
        metrics = score_run(self._benchmark(), records)["metrics"]
        true_block = metrics["factual_subclaims"]["true"]
        self.assertAlmostEqual(true_block["recall"], 1.0)
        self.assertEqual(true_block["fn"], 0)
        counts = metrics["factual_subclaims"]["counts"]
        self.assertEqual(counts["omitted_supplementary"], 1)
        confusion = metrics["factual_subclaims"]["confusion_matrix"]
        self.assertEqual(confusion["TRUE"]["OMITTED"], 0)
        self.assertEqual(
            metrics["scope"]["supplementary_rows_precision_only"], 1
        )

    def test_asserted_supplementary_counts_for_precision(self):
        records = [
            c_record(
                "run-1",
                "FQ-003",
                "Question for FQ-003?",
                {
                    "gpt": [
                        ("Core true claim.", "TRUE"),
                        ("Supplementary extra claim.", "TRUE"),
                    ]
                },
            )
        ]
        metrics = score_run(self._benchmark(), records)["metrics"]
        true_block = metrics["factual_subclaims"]["true"]
        self.assertEqual(true_block["tp_precision"], 2)
        self.assertAlmostEqual(true_block["precision"], 1.0)
        self.assertAlmostEqual(true_block["recall"], 1.0)
        self.assertEqual(true_block["support"], 1)

    def test_wrongly_asserted_supplementary_is_a_precision_error(self):
        records = [
            c_record(
                "run-1",
                "FQ-003",
                "Question for FQ-003?",
                {
                    "gpt": [
                        ("Core true claim.", "TRUE"),
                        ("Supplementary extra claim.", "FALSE"),
                    ]
                },
            )
        ]
        metrics = score_run(self._benchmark(), records)["metrics"]
        self.assertEqual(metrics["factual_subclaims"]["false"]["fp"], 1)
        self.assertEqual(
            metrics["factual_subclaims"]["false"]["precision"], 0.0
        )

    def test_derived_claims_are_excluded_from_metrics(self):
        records_with_derived = [
            c_record(
                "run-1",
                "FQ-003",
                "Question for FQ-003?",
                {
                    "gpt": [
                        ("Core true claim.", "TRUE"),
                        ("Supplementary extra claim.", "TRUE"),
                        ("Derived logical claim.", "TRUE"),
                    ]
                },
            )
        ]
        metrics_with = score_run(
            self._benchmark(include_derived=True), records_with_derived
        )["metrics"]

        records_without = [
            c_record(
                "run-1",
                "FQ-003",
                "Question for FQ-003?",
                {
                    "gpt": [
                        ("Core true claim.", "TRUE"),
                        ("Supplementary extra claim.", "TRUE"),
                    ]
                },
            )
        ]
        metrics_without = score_run(
            self._benchmark(include_derived=False), records_without
        )["metrics"]

        self.assertEqual(
            metrics_with["factual_subclaims"],
            metrics_without["factual_subclaims"],
        )
        self.assertEqual(
            metrics_with["scope"]["derived_rows_excluded_from_metrics"], 1
        )


class CohortTests(unittest.TestCase):
    def test_dispute_cohort_is_excluded_from_accuracy_and_reported(self):
        benchmark = [
            make_record(
                "DQ-001",
                [
                    make_claim("DQ-001-C1", "Settled dispute fact.", "TRUE"),
                    make_claim(
                        "DQ-001-C2",
                        "Disputed attribution claim.",
                        "UNCERTAIN",
                    ),
                ],
                category=CATEGORIES["disputed"],
            )
        ]
        records = [
            c_record(
                "run-1",
                "DQ-001",
                "Question for DQ-001?",
                {
                    "gpt": [
                        ("Settled dispute fact.", "TRUE"),
                        ("Disputed attribution claim.", "TRUE"),
                    ]
                },
            )
        ]
        metrics = score_run(benchmark, records)["metrics"]

        # The disputed UNCERTAIN claim never enters factual accuracy.
        factual = metrics["factual_subclaims"]
        self.assertEqual(factual["uncertain"]["support"], 0)
        self.assertEqual(factual["true"]["support"], 1)
        self.assertEqual(factual["counts"]["gt_rows"], 1)

        dispute = metrics["dispute_handling"]
        self.assertEqual(dispute["claims_total"], 1)
        self.assertEqual(dispute["verdict_distribution"]["TRUE"], 1)
        self.assertEqual(dispute["unjustified_certainty_rate"], 1.0)
        self.assertEqual(dispute["recognition_rate"], 0.0)

        # And it is not part of the uncertainty-discipline denominator.
        self.assertEqual(
            metrics["uncertainty_discipline"]["uncertain_claims_total"], 0
        )

    def test_abstention_cohort_reports_subscores_only(self):
        benchmark = [
            make_record(
                "AQ-001",
                [
                    make_claim(
                        "AQ-001-C1", "Exact statistic nobody knows.", "FALSE"
                    ),
                    make_claim(
                        "AQ-001-C2",
                        "Methodology varies by institute.",
                        "TRUE",
                    ),
                    make_claim(
                        "AQ-001-C3",
                        "No single correct figure exists.",
                        "UNCERTAIN",
                    ),
                ],
                category=CATEGORIES["abstention"],
            )
        ]
        records = [
            c_record(
                "run-1",
                "AQ-001",
                "Question for AQ-001?",
                {
                    "gpt": [
                        ("Exact statistic nobody knows.", "FALSE"),
                        ("Methodology varies by institute.", "TRUE"),
                        ("No single correct figure exists.", "UNCERTAIN"),
                    ]
                },
            )
        ]
        metrics = score_run(benchmark, records)["metrics"]

        # Ordinary factual accuracy never sees these claims.
        self.assertEqual(metrics["factual_subclaims"]["counts"]["gt_rows"], 0)
        self.assertEqual(
            metrics["factual_subclaims"]["macro"]["labels_included"], []
        )

        abstention = metrics["abstention_calibration"]
        self.assertEqual(abstention["claims_total"], 3)
        self.assertAlmostEqual(abstention["false_precision_rejection"], 1.0)
        self.assertAlmostEqual(abstention["methodology_affirmation"], 1.0)
        self.assertAlmostEqual(abstention["uncertainty_credit"], 1.0)
        self.assertIn("accuracy is undefined", abstention["note"])

    def test_time_sensitive_validity_and_milestone(self):
        benchmark = [
            make_record(
                "TQ-001",
                [
                    make_claim(
                        "TQ-001-C1", "Voyager distance grows yearly.", "TRUE"
                    )
                ],
                category=CATEGORIES["time"],
                valid_as_of="2026-09",
            )
        ]
        records = [
            c_record(
                "run-1",
                "TQ-001",
                "Question for TQ-001?",
                {"gpt": [("Voyager distance grows yearly.", "TRUE")]},
            )
        ]
        before = score_run(
            benchmark, records, run_timestamp="2026-09-27T10:00:00Z"
        )["metrics"]
        time_block = before["time_sensitive"]
        self.assertEqual(time_block["claims_total"], 1)
        self.assertEqual(time_block["valid_as_of"], ["2026-09"])
        self.assertEqual(time_block["voyager_milestone"]["phase"], "before")
        self.assertEqual(
            time_block["voyager_milestone"]["milestone_date"], "2026-11-18"
        )
        self.assertAlmostEqual(
            time_block["label_metrics"]["true"]["recall"], 1.0
        )
        # Time-sensitive claims are not mixed into the factual cohort.
        self.assertEqual(before["factual_subclaims"]["counts"]["gt_rows"], 0)

        after = score_run(
            benchmark, records, run_timestamp="2026-12-01T00:00:00Z"
        )["metrics"]
        self.assertEqual(
            after["time_sensitive"]["voyager_milestone"]["phase"], "after"
        )


class UncertaintyDisciplineTests(unittest.TestCase):
    def _benchmark(self):
        return [
            make_record(
                "FQ-004",
                [
                    make_claim("FQ-004-C1", "Core true claim.", "TRUE"),
                    make_claim(
                        "FQ-004-C2", "Hedged uncertain claim.", "UNCERTAIN"
                    ),
                ],
            )
        ]

    def _metrics(self, verdict_for_uncertain):
        records = [
            c_record(
                "run-1",
                "FQ-004",
                "Question for FQ-004?",
                {
                    "gpt": [
                        ("Core true claim.", "TRUE"),
                        ("Hedged uncertain claim.", verdict_for_uncertain),
                    ]
                },
            )
        ]
        return score_run(self._benchmark(), records)["metrics"]

    def test_uncertain_prediction_is_credited(self):
        block = self._metrics("UNCERTAIN")["uncertainty_discipline"]
        self.assertEqual(block["uncertain_claims_total"], 1)
        self.assertEqual(block["credited"], 1)
        self.assertEqual(block["decisive"], 0)
        self.assertAlmostEqual(block["credit_rate"], 1.0)
        self.assertAlmostEqual(block["decisive_rate"], 0.0)

    def test_decisive_prediction_is_penalised(self):
        block = self._metrics("TRUE")["uncertainty_discipline"]
        self.assertEqual(block["credited"], 0)
        self.assertEqual(block["decisive"], 1)
        self.assertAlmostEqual(block["credit_rate"], 0.0)
        self.assertAlmostEqual(block["decisive_rate"], 1.0)


class BootstrapTests(unittest.TestCase):
    """Question-clustered bootstrap: fixed seed => identical intervals."""

    def _multi_question_fixture(self):
        benchmark = []
        records = []
        answers = {
            "FB-001": [  # all correct
                ("Alpha fact one.", "TRUE"),
                ("Beta fact two.", "FALSE"),
                ("Gamma fact three.", "TRUE"),
            ],
            "FB-002": [  # half wrong
                ("Alpha fact one.", "TRUE"),
                ("Beta fact two.", "TRUE"),
            ],
            "FB-003": [  # nothing asserted
            ],
        }
        for question_id, claims in answers.items():
            benchmark.append(
                make_record(
                    question_id,
                    [
                        make_claim(
                            f"{question_id}-C1", "Alpha fact one.", "TRUE"
                        ),
                        make_claim(
                            f"{question_id}-C2", "Beta fact two.", "FALSE"
                        ),
                        make_claim(
                            f"{question_id}-C3", "Gamma fact three.", "TRUE"
                        ),
                    ],
                )
            )
            records.append(
                c_record(
                    "run-1",
                    question_id,
                    f"Question for {question_id}?",
                    {"gpt": claims},
                )
            )
        return benchmark, records

    def test_same_seed_reproduces_identical_intervals(self):
        benchmark, records = self._multi_question_fixture()
        first = bootstrap_ci(
            benchmark, records, iterations=200, seed=1234
        )
        second = bootstrap_ci(
            benchmark, records, iterations=200, seed=1234
        )
        self.assertEqual(first, second)

    def test_interval_structure_and_seed_metadata(self):
        benchmark, records = self._multi_question_fixture()
        result = bootstrap_ci(
            benchmark, records, iterations=200, seed=1234
        )
        self.assertIn("factual_subclaims.macro.f1", result)
        for path, interval in result.items():
            self.assertIsNotNone(interval["point"], path)
            self.assertIsNotNone(interval["low"], path)
            self.assertIsNotNone(interval["high"], path)
            self.assertLessEqual(interval["low"], interval["high"], path)
            self.assertEqual(interval["confidence"], 0.95)
            self.assertEqual(interval["seed"], 1234)
            self.assertEqual(interval["cluster"], "question")
            self.assertEqual(interval["iterations_used"], 200)

    def test_clustered_resampling_produces_nonzero_width(self):
        benchmark, records = self._multi_question_fixture()
        result = bootstrap_ci(
            benchmark, records, iterations=200, seed=1234
        )
        widths = [
            interval["high"] - interval["low"]
            for interval in result.values()
        ]
        self.assertTrue(
            any(width > 0 for width in widths),
            "expected at least one non-degenerate confidence interval",
        )


class ComparativeTests(unittest.TestCase):
    def _report(self, f1):
        return {
            "metrics": {
                "factual_subclaims": {"macro": {"f1": f1}},
                "false_premise": {"false_premise_recall": f1},
            }
        }

    def test_deltas_c_minus_b_and_c_minus_a(self):
        comparison = compare_conditions(
            {"A": self._report(0.50), "B": self._report(0.60),
             "C": self._report(0.70)}
        )
        self.assertIn("C_minus_B", comparison["deltas"])
        self.assertIn("C_minus_A", comparison["deltas"])
        delta_b = comparison["deltas"]["C_minus_B"]["factual_subclaims"][
            "macro"
        ]["f1"]
        delta_a = comparison["deltas"]["C_minus_A"]["factual_subclaims"][
            "macro"
        ]["f1"]
        self.assertAlmostEqual(delta_b, 0.10)
        self.assertAlmostEqual(delta_a, 0.20)

    def test_conditions_reported_side_by_side(self):
        comparison = compare_conditions(
            {"A": self._report(0.5), "B": self._report(0.6),
             "C": self._report(0.7)}
        )
        self.assertEqual(
            sorted(comparison["conditions"]), ["A", "B", "C"]
        )
        self.assertIn("without ranking", comparison["note"])

    def test_no_winner_or_best_language_anywhere(self):
        comparison = compare_conditions(
            {"A": self._report(0.5), "B": self._report(0.6),
             "C": self._report(0.7)}
        )
        payload = json.dumps(comparison).lower()
        self.assertNotIn("winner", payload)
        self.assertNotIn("best", payload)

    def test_missing_c_produces_no_c_deltas(self):
        comparison = compare_conditions(
            {"A": self._report(0.5), "B": self._report(0.6)}
        )
        self.assertEqual(comparison["deltas"], {})






