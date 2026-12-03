"""Unit tests for the research harness (evaluate.research_harness).

All provider runners and the pipeline entry point are mocked: no API calls,
no web requests, no backend execution.
"""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from evaluate.research_harness import (
    CONDITION_C_EXTRA_FIELDS,
    RECORD_FIELDS,
    build_plan,
    main,
    run_condition_a,
    run_condition_b,
    run_condition_c,
    write_run_file,
)
from evaluate.research_scorer import score_run
from research_test_utils import factual_benchmark


def _benchmark_subset():
    return factual_benchmark()


class CliEntryPointsTests(unittest.TestCase):
    def test_help_exits_zero(self):
        with self.assertRaises(SystemExit) as ctx:
            main(["--help"])
        self.assertEqual(ctx.exception.code, 0)

    def test_dry_run_makes_no_provider_calls(self):
        stdout = io.StringIO()
        with patch(
            "evaluate.research_harness._resolve_raw_runner"
        ) as resolve_runner, patch(
            "evaluate.research_harness._resolve_compare_fn"
        ) as resolve_compare, redirect_stdout(stdout):
            exit_code = main(
                [
                    "--dry-run",
                    "--condition",
                    "all",
                    "--limit",
                    "3",
                    "--run-id",
                    "unit-dry-run",
                ]
            )
        self.assertEqual(exit_code, 0)
        resolve_runner.assert_not_called()
        resolve_compare.assert_not_called()

        plan = json.loads(stdout.getvalue())
        self.assertTrue(plan["dry_run"])
        self.assertFalse(plan["provider_calls_made"])
        self.assertFalse(plan["web_requests_made"])
        self.assertTrue(plan["frozen_benchmark_unchanged"])
        self.assertEqual(plan["dataset_records"], 60)
        self.assertEqual(plan["questions_in_scope"], 3)
        self.assertEqual(
            sorted(plan["conditions"]), ["A", "B", "C"]
        )
        self.assertEqual(
            plan["conditions"]["B"]["providers"], ["gpt", "gemini", "grok"]
        )
        self.assertEqual(
            plan["conditions"]["C"]["entry_point"],
            "backend.main.comparison_orchestrator.compare",
        )

    def test_dry_run_plan_can_be_built_directly(self):
        from evaluate.research_harness import (
            DEFAULT_DATASET,
            FROZEN_BENCHMARK_SHA256,
        )
        from evaluate.research_scorer import (
            DEFAULT_BENCHMARK,
            benchmark_sha256,
            load_benchmark,
        )

        plan = build_plan(
            dataset_path=DEFAULT_DATASET,
            conditions=["C"],
            limit=None,
            provider="gpt",
            output_dir=Path("evaluate/research_runs"),
            run_id="unit-plan",
            benchmark_records=load_benchmark(DEFAULT_BENCHMARK),
            dataset_sha256=benchmark_sha256(DEFAULT_BENCHMARK),
        )
        self.assertEqual(plan["dataset_records"], 60)
        self.assertIs(plan["frozen_benchmark_unchanged"], True)
        self.assertEqual(
            plan["dataset_sha256"].upper(), FROZEN_BENCHMARK_SHA256
        )



class ConditionATests(unittest.TestCase):
    def test_record_schema_and_values(self):
        runner = lambda question: "Alpha fact one."  # noqa: E731
        records = run_condition_a(
            _benchmark_subset(), "run-a", provider="gpt", runner=runner
        )
        self.assertEqual(len(records), 1)
        record = records[0]
        for field in RECORD_FIELDS:
            self.assertIn(field, record)
        self.assertEqual(record["run_id"], "run-a")
        self.assertEqual(record["condition"], "A")
        self.assertEqual(record["question_id"], "FQ-001")
        self.assertEqual(record["provider"], "gpt")
        self.assertEqual(record["raw_answer"], "Alpha fact one.")
        self.assertEqual(record["status"], "success")
        self.assertGreaterEqual(record["latency_s"], 0.0)
        self.assertIsNone(record["error"])

    def test_provider_failure_is_recorded_not_raised(self):
        def failing_runner(question):
            raise RuntimeError("provider down")

        records = run_condition_a(
            _benchmark_subset(), "run-a", provider="gpt",
            runner=failing_runner,
        )
        record = records[0]
        self.assertEqual(record["status"], "error")
        self.assertIsNone(record["raw_answer"])
        self.assertIn("provider down", record["error"])

    def test_condition_a_records_round_trip_through_scorer(self):
        records = run_condition_a(
            _benchmark_subset(),
            "run-a",
            provider="gpt",
            runner=lambda question: (
                "Alpha fact one. Gamma fact three."
            ),
        )
        metrics = score_run(factual_benchmark(), records)["metrics"]
        self.assertAlmostEqual(
            metrics["factual_subclaims"]["true"]["recall"], 1.0
        )
        self.assertEqual(
            metrics["factual_subclaims"]["counts"]["omitted_core"], 1
        )


class ConditionBTests(unittest.TestCase):
    def test_three_providers_with_partial_failure(self):
        runners = {
            "gpt": lambda question: "Alpha fact one.",
            "gemini": lambda question: (_ for _ in ()).throw(
                RuntimeError("quota exceeded")
            ),
            "grok": lambda question: "Alpha fact one.",
        }
        records = run_condition_b(
            _benchmark_subset(), "run-b", runners=runners
        )
        self.assertEqual(len(records), 3)
        by_provider = {record["provider"]: record for record in records}
        self.assertEqual(
            sorted(by_provider), ["gemini", "gpt", "grok"]
        )
        self.assertEqual(by_provider["gpt"]["status"], "success")
        self.assertEqual(by_provider["grok"]["status"], "success")
        self.assertEqual(by_provider["gemini"]["status"], "error")
        self.assertIn("quota exceeded", by_provider["gemini"]["error"])
        for record in records:
            self.assertEqual(record["condition"], "B")
            for field in RECORD_FIELDS:
                self.assertIn(field, record)


class ConditionCTests(unittest.TestCase):
    def _fake_compare(self, question):
        return {
            "question": question,
            "models": [
                {
                    "model": "GPT-OSS 120B",
                    "model_key": "gpt",
                    "status": "verified",
                    "answer": "Alpha fact one.",
                    "verification_status": "COMPLETED",
                    "claims": [
                        {
                            "claim_id": "claim_1",
                            "claim": "Alpha fact one.",
                            "verdict": "TRUE",
                            "confidence": 0.9,
                            "evidence": [
                                {
                                    "url": "https://example.org/e",
                                    "evidence_label": "SUPPORTS",
                                }
                            ],
                            "supporting_sources": [],
                            "contradicting_sources": [],
                            "retrieval_status": "SUCCESS",
                            "retrieval_telemetry": {
                                "providers_attempted": ["tavily"]
                            },
                            "queries": ["alpha fact"],
                            "errors": [],
                        }
                    ],
                    "overall": {},
                    "overall_score": 1.0,
                },
                {
                    "model": "Gemini",
                    "model_key": "gemini",
                    "status": "unavailable",
                    "answer": None,
                    "claims": [],
                    "error_category": "provider_outage",
                    "error": "RuntimeError: down",
                },
            ],
            "ranking": [{"rank": 1, "model_key": "gpt"}],
            "best_answer": "Alpha fact one.",
            "best_model_key": "gpt",
            "telemetry": {"configured_models": 2, "available_models": 1},
        }

    def test_condition_c_preserves_claims_verdicts_evidence_retrieval(self):
        records = run_condition_c(
            _benchmark_subset(), "run-c", compare_fn=self._fake_compare
        )
        self.assertEqual(len(records), 1)
        record = records[0]
        for field in RECORD_FIELDS:
            self.assertIn(field, record)
        for field in CONDITION_C_EXTRA_FIELDS:
            self.assertIn(field, record)

        self.assertEqual(record["condition"], "C")
        self.assertEqual(record["provider"], "clearcompare_pipeline")
        self.assertEqual(record["status"], "success")
        self.assertEqual(record["raw_answer"], "Alpha fact one.")
        self.assertGreaterEqual(record["latency_s"], 0.0)

        claims = record["extracted_claims"]
        self.assertEqual(len(claims), 1)
        claim = claims[0]
        self.assertEqual(claim["model_key"], "gpt")
        self.assertEqual(claim["verdict"], "TRUE")
        self.assertEqual(claim["retrieval_status"], "SUCCESS")
        self.assertTrue(claim["evidence"])
        self.assertEqual(
            claim["retrieval_telemetry"]["providers_attempted"], ["tavily"]
        )

        summary = record["retrieval_summary"]
        self.assertEqual(summary["gpt"]["model_status"], "verified")
        self.assertEqual(summary["gpt"]["retrieval_statuses"], ["SUCCESS"])
        self.assertEqual(summary["gemini"]["model_status"], "unavailable")

        # The complete pipeline output is preserved verbatim.
        self.assertEqual(
            record["pipeline_output"]["models"][0]["model_key"], "gpt"
        )
        self.assertEqual(
            record["pipeline_output"]["telemetry"]["available_models"], 1
        )

    def test_condition_c_error_path(self):
        def broken_compare(question):
            raise ValueError("question cannot be empty")

        records = run_condition_c(
            _benchmark_subset(), "run-c", compare_fn=broken_compare
        )
        record = records[0]
        self.assertEqual(record["status"], "error")
        self.assertIn("question cannot be empty", record["error"])
        self.assertEqual(record["extracted_claims"], [])
        self.assertIsNone(record["pipeline_output"])

    def test_condition_c_claims_flow_into_scorer(self):
        def compare_with_full_answer(question):
            output = self._fake_compare(question)
            model = output["models"][0]
            model["claims"].append(
                {
                    "claim_id": "claim_2",
                    "claim": "Gamma fact three.",
                    "verdict": "TRUE",
                    "confidence": 0.8,
                    "evidence": [],
                    "supporting_sources": [],
                    "contradicting_sources": [],
                    "retrieval_status": "SUCCESS",
                    "retrieval_telemetry": {},
                    "queries": [],
                    "errors": [],
                }
            )
            return output

        records = run_condition_c(
            _benchmark_subset(), "run-c", compare_fn=compare_with_full_answer
        )
        metrics = score_run(factual_benchmark(), records)["metrics"]
        self.assertAlmostEqual(
            metrics["factual_subclaims"]["true"]["recall"], 1.0
        )
        # Unavailable model is separated as a provider failure.
        status = metrics["scope"]["provider_status"]
        self.assertEqual(status.get("gemini|unavailable"), 1)
        self.assertEqual(
            metrics["scope"]["retrieval_status_distribution"].get("SUCCESS"),
            2,
        )


class SchemaParityTests(unittest.TestCase):
    def test_a_b_c_share_base_schema_and_c_adds_pipeline_fields(self):
        def runner(question):
            return "Alpha fact one."

        record_a = run_condition_a(
            _benchmark_subset(), "r", provider="gpt", runner=runner
        )[0]
        record_b = run_condition_b(
            _benchmark_subset(),
            "r",
            runners={name: runner for name in ("gpt", "gemini", "grok")},
        )[0]
        record_c = run_condition_c(
            _benchmark_subset(),
            "r",
            compare_fn=lambda question: {
                "question": question,
                "models": [],
                "best_answer": "answer",
            },
        )[0]

        for record in (record_a, record_b, record_c):
            for field in RECORD_FIELDS:
                self.assertIn(
                    field,
                    record,
                    f"{field} missing in condition {record['condition']}",
                )
        for field in CONDITION_C_EXTRA_FIELDS:
            self.assertNotIn(field, record_a)
            self.assertNotIn(field, record_b)
            self.assertIn(field, record_c)


class RunFileWriteTests(unittest.TestCase):
    def test_write_run_file_and_no_overwrite(self):
        records = run_condition_a(
            _benchmark_subset(),
            "write-run",
            provider="gpt",
            runner=lambda question: "Alpha fact one.",
        )
        with tempfile.TemporaryDirectory() as tmp:
            from evaluate.research_scorer import DEFAULT_BENCHMARK

            path = write_run_file(
                output_dir=Path(tmp),
                run_id="write-run",
                condition="A",
                records=records,
                dataset_path=DEFAULT_BENCHMARK,
                started_utc="2026-09-27T00:00:00Z",
            )
            self.assertTrue(path.is_file())
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["condition"], "A")
            self.assertEqual(len(payload["records"]), 1)
            self.assertEqual(
                payload["dataset_sha256"].upper(),
                "93C12F5168A99A78378A8C2648553CA090BDF5C1EBB450AB53FADD3306C577AD",
            )
            manifest = json.loads(
                (path.parent / "manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["files"]["A"], "A.json")

            with self.assertRaises(FileExistsError):
                write_run_file(
                    output_dir=Path(tmp),
                    run_id="write-run",
                    condition="A",
                    records=records,
                    dataset_path=DEFAULT_BENCHMARK,
                    started_utc="2026-09-27T00:00:00Z",
                )


