import asyncio
import unittest
from unittest.mock import patch

from evaluate.run_evaluation import (
    ANSWER_NOT_SCORED,
    answer_is_scorable,
    compute_metrics,
    project_provider,
    render_summary,
)

from backend.model_comparison.orchestrator import (
    ModelComparisonOrchestrator,
    ModelDefinition,
    _provider_error_category,
    score_verified_answer,
)


def verification(*verdicts):
    claims = [{"claim": f"Claim {index}", "verdict": value, "confidence": 0.9, "evidence": [{}]}
              for index, value in enumerate(verdicts, start=1)]
    grounded = sum(value in {"TRUE", "FALSE"} for value in verdicts)
    return {
        "claims": claims,
        "overall": {"evidence_coverage": grounded / len(verdicts), "verdict": "HIGH_CREDIBILITY"},
        "verified_response": "Verified answer",
    }


class FakeVerifier:
    def __init__(self, outputs):
        self.outputs = outputs

    def verify(self, answer):
        if answer == "tavily-failure":
            raise RuntimeError("Tavily unavailable")
        return self.outputs[answer]


class ModelComparisonTests(unittest.TestCase):
    def test_same_question_is_sent_to_every_model_and_ranked(self):
        received = []
        def runner(answer):
            def run(question):
                received.append(question)
                return answer
            return run

        orchestrator = ModelComparisonOrchestrator(
            FakeVerifier({"best": verification("TRUE", "TRUE"), "weak": verification("TRUE", "FALSE")}),
            [ModelDefinition("first", "First", runner("weak")), ModelDefinition("second", "Second", runner("best"))],
        )
        output = orchestrator.compare(" Who invented the telephone? ")
        self.assertEqual(received, ["Who invented the telephone?", "Who invented the telephone?"])
        self.assertEqual(output["best_model"], "Second")
        self.assertEqual(output["ranking"][0]["model"], "Second")
        self.assertEqual(output["models"][1]["true_claims"], 2)

    def test_model_and_tavily_failures_do_not_stop_other_models(self):
        orchestrator = ModelComparisonOrchestrator(
            FakeVerifier({"good": verification("TRUE")}),
            [
                ModelDefinition("bad-api", "Bad API", lambda question: (_ for _ in ()).throw(RuntimeError("model offline"))),
                ModelDefinition("bad-web", "Bad web", lambda question: "tavily-failure"),
                ModelDefinition("good", "Good", lambda question: "good"),
            ],
        )
        output = orchestrator.compare("A question")
        self.assertEqual(output["telemetry"]["available_models"], 1)
        self.assertEqual(output["best_model"], "Good")
        self.assertEqual([model["status"] for model in output["models"]], ["unavailable", "unavailable", "verified"])

    def test_scoring_distinguishes_false_from_uncertain(self):
        true_score = score_verified_answer(verification("TRUE", "TRUE"))
        uncertain_score = score_verified_answer(verification("UNCERTAIN", "UNCERTAIN"))
        false_score = score_verified_answer(verification("FALSE", "FALSE"))
        self.assertGreater(true_score["overall_score"], uncertain_score["overall_score"])
        self.assertGreater(uncertain_score["overall_score"], false_score["overall_score"])

    def test_provider_blocked_status_is_preserved_not_relabelled_as_false(self):
        blocked = verification("UNCERTAIN")
        blocked["claims"][0]["retrieval_status"] = "PROVIDER_BLOCKED"
        orchestrator = ModelComparisonOrchestrator(
            FakeVerifier({"answer": blocked}),
            [ModelDefinition("model", "Model", lambda question: "answer")],
        )
        model = orchestrator.compare("A question")["models"][0]
        self.assertEqual(model["verification_status"], "PROVIDER_BLOCKED")
        self.assertEqual(model["claims"][0]["verdict"], "UNCERTAIN")

    def test_provider_blocked_birthplace_claim_stays_uncertain_with_zero_evidence(self):
        blocked = verification("UNCERTAIN")
        claim = blocked["claims"][0]
        claim.update({
            "claim": "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "verdict": "UNCERTAIN",
            "confidence": 0.0,
            "evidence": [],
            "retrieval_status": "PROVIDER_BLOCKED",
            "retrieval_telemetry": {"providers_failed": ["tavily"]},
            "errors": ["tavily: HTTPError: 432 Client Error"],
        })
        orchestrator = ModelComparisonOrchestrator(
            FakeVerifier({"answer": blocked}),
            [ModelDefinition("model", "Model", lambda question: "answer")],
        )
        model = orchestrator.compare("A question")["models"][0]
        self.assertEqual(model["verification_status"], "PROVIDER_BLOCKED")
        self.assertEqual(model["claims"][0]["verdict"], "UNCERTAIN")
        self.assertEqual(model["claims"][0]["confidence"], 0.0)
        self.assertEqual(model["claims"][0]["evidence"], [])
        self.assertEqual(model["claims"][0]["retrieval_status"], "PROVIDER_BLOCKED")
        self.assertEqual(model["uncertain_claims"], 1)
        self.assertEqual(model["source_count"], 0)

    def test_empty_question_is_rejected(self):
        orchestrator = ModelComparisonOrchestrator(FakeVerifier({}), [])
        with self.assertRaises(ValueError):
            orchestrator.compare(" ")

    def test_provider_credit_errors_have_safe_categories(self):
        self.assertEqual(
            _provider_error_category(RuntimeError("credit_balance_exhausted")),
            "INSUFFICIENT_CREDITS",
        )
        self.assertEqual(
            _provider_error_category(RuntimeError("team doesn't have any credits or licenses yet")),
            "INSUFFICIENT_CREDITS_OR_LICENSE",
        )


class EvaluationVisibilityTests(unittest.TestCase):
    def _blocked_provider(self):
        return {
            "model_key": "grok",
            "model": "Grok-2",
            "status": "verified",
            "verification_status": "PROVIDER_BLOCKED",
            "answer": "Alexander Graham Bell was born in Edinburgh, Scotland.",
            "rank": 1,
            "claims": [{
                "claim_id": "claim_1",
                "claim": "Alexander Graham Bell was born in Edinburgh, Scotland.",
                "verdict": "UNCERTAIN",
                "confidence": 0.0,
                "evidence": [],
                "supporting_sources": [],
                "contradicting_sources": [],
                "retrieval_status": "PROVIDER_BLOCKED",
                "retrieval_telemetry": {"providers_failed": ["tavily"]},
                "errors": ["tavily: HTTPError: 432 Client Error"],
                "queries": ["Alexander Graham Bell birthplace"],
            }],
            "overall": {},
            "accuracy_score": 20.0,
            "evidence_score": 0.0,
            "confidence_score": 0.0,
            "overall_score": 10.0,
            "total_claims": 1,
            "true_claims": 0,
            "false_claims": 0,
            "uncertain_claims": 1,
            "average_confidence": 0.0,
            "evidence_coverage": 0.0,
            "source_count": 0,
            "scoring_explanation": "0/1 claims supported.",
            "verified_response": "Alexander Graham Bell was born in Edinburgh, Scotland. [UNCERTAIN]",
        }

    def test_projection_preserves_blocked_fields(self):
        projected = project_provider(self._blocked_provider())
        self.assertEqual(projected["verification_status"], "PROVIDER_BLOCKED")
        self.assertEqual(projected["claims"][0]["retrieval_status"], "PROVIDER_BLOCKED")
        self.assertEqual(projected["claims"][0]["verdict"], "UNCERTAIN")
        self.assertEqual(projected["claims"][0]["confidence"], 0.0)
        self.assertEqual(projected["claims"][0]["supporting_source_count"], 0)

    def test_metrics_and_summary_expose_blocked(self):
        projected = project_provider(self._blocked_provider())
        records = [{
            "test_id": "cc-001",
            "question": "Where was Alexander Graham Bell born?",
            "status": "COMPLETED",
            "application_output": {"ranking": [{"model_key": "grok"}]},
            "providers": [projected],
            "elapsed_seconds": 1.0,
        }]
        config = [{"provider_id": "grok", "provider_name": "Grok-2", "runner_function": "ask_grok"}]
        metrics = compute_metrics(records, config)
        self.assertEqual(metrics["evidence"]["claim_retrieval_status_distribution"], {"PROVIDER_BLOCKED": 1})
        self.assertEqual(metrics["claim_statistics"]["uncertain"], 1)
        per = metrics["claim_statistics"]["per_provider"]["grok"]
        self.assertEqual(per["uncertain_provider_blocked"], 1)
        self.assertEqual(per["uncertain_other"], 0)
        summary = render_summary("test-run", records, metrics, config, {
            "started_utc": "s", "finished_utc": "f", "dataset_path": "d",
            "dataset_sha256": "abc", "entry_point": "test",
        })
        self.assertIn("PROVIDER_BLOCKED", summary)
        self.assertIn("provider-blocked 1/1 claims", summary)
        self.assertIn("not disproven", summary)


class UnscoredAnswerTests(unittest.TestCase):
    """An answer with no extracted claims was never measured.

    ``score_verified_answer`` returns numeric 0.0 placeholders in that case,
    and averaging those as "zero out of one hundred" silently reported a
    provider as far worse than it was. The harness must show ``n/a`` and keep
    such answers out of every aggregate.
    """

    def _answer_row(self, overall_score, total_claims, scorable):
        measured = total_claims > 0
        return {
            "model_key": "grok",
            "model": "Grok-2",
            "status": "verified",
            "verification_status": "COMPLETED",
            "answer": "Some generated answer.",
            "rank": 1,
            "claims": [{"claim": f"Claim {index}", "verdict": "TRUE", "confidence": 0.9,
                        "evidence": [{}]} for index in range(1, total_claims + 1)],
            "overall": {"evidence_coverage": 1.0 if measured else 0.0},
            "accuracy_score": overall_score,
            "evidence_score": 100.0 if measured else 0.0,
            "confidence_score": 90.0 if measured else 0.0,
            "overall_score": overall_score,
            "total_claims": total_claims,
            "true_claims": total_claims,
            "false_claims": 0,
            "uncertain_claims": 0,
            "average_confidence": 0.9 if measured else 0.0,
            "evidence_coverage": 1.0 if measured else 0.0,
            "source_count": 6 if measured else 0,
            "scorable": scorable,
            "scoring_explanation": "measured" if measured else "placeholders",
            "verified_response": "verified",
        }

    def _metrics_and_summary(self, rows):
        records = [{
            "test_id": f"cc-{index:03d}",
            "question": f"Question {index}?",
            "status": "COMPLETED",
            "application_output": {"ranking": [{"model_key": "grok"}]},
            "providers": [project_provider(row)],
            "elapsed_seconds": 1.0,
        } for index, row in enumerate(rows, start=1)]
        config = [{"provider_id": "grok", "provider_name": "Grok-2", "runner_function": "ask_grok"}]
        metrics = compute_metrics(records, config)
        summary = render_summary("test-run", records, metrics, config, {
            "started_utc": "s", "finished_utc": "f", "dataset_path": "d",
            "dataset_sha256": "abc", "entry_point": "test",
        })
        return metrics, summary

    def test_zero_claim_answer_reports_that_nothing_was_measured(self):
        score = score_verified_answer({"claims": [], "overall": {}})
        self.assertFalse(score["scorable"])
        self.assertEqual(score["total_claims"], 0)
        self.assertIn("placeholders", score["scoring_explanation"])
        self.assertTrue(score_verified_answer(verification("TRUE"))["scorable"])

    def test_placeholder_scores_are_excluded_from_every_average(self):
        metrics, summary = self._metrics_and_summary([
            self._answer_row(80.0, 2, True),
            self._answer_row(0.0, 0, False),
        ])
        scoring = metrics["scoring"]
        self.assertEqual(scoring["average_reliability_score_by_provider"]["grok"], 80.0)
        self.assertEqual(scoring["scored_answers_per_provider"]["grok"], 1)
        self.assertEqual(scoring["unscored_answers_per_provider"]["grok"], 1)
        self.assertEqual(scoring["reliability_score_distribution"]["min"], 80.0)
        self.assertIn(ANSWER_NOT_SCORED, summary)
        self.assertIn("Unscored answers per provider", summary)

    def test_legacy_zero_claim_artifacts_are_recognised_without_the_flag(self):
        # Artifacts recorded before `scorable` existed must still be treated
        # as unmeasured rather than as a worst-possible score.
        legacy = self._answer_row(0.0, 0, False)
        legacy.pop("scorable")
        metrics, _ = self._metrics_and_summary([
            self._answer_row(80.0, 2, True),
            legacy,
        ])
        self.assertEqual(metrics["scoring"]["average_reliability_score_by_provider"]["grok"], 80.0)
        self.assertEqual(metrics["scoring"]["unscored_answers_per_provider"]["grok"], 1)

    def test_scorable_helper_boundaries(self):
        self.assertFalse(answer_is_scorable({}))  # provider never answered
        self.assertFalse(answer_is_scorable({"total_claims": 0, "overall_score": 0.0}))
        self.assertFalse(answer_is_scorable({"scorable": False, "total_claims": 0}))
        self.assertTrue(answer_is_scorable({"scorable": True, "total_claims": 1,
                                            "overall_score": 12.5}))
        self.assertTrue(answer_is_scorable({"overall_score": 12.5}))  # no claim count

    def test_provider_failure_is_reported_as_an_availability_failure(self):
        # This is the shape the orchestrator actually records for a failure:
        # no score fields at all, only overall_score=None plus the category.
        # Failures belong to provider availability, not to the unscored count,
        # so the two numbers never double-book the same answer.
        row = {
            "model_key": "grok", "model": "Grok-2", "status": "unavailable",
            "answer": None, "claims": [], "overall_score": None,
            "error_category": "PROVIDER_REQUEST_FAILED",
            "error": "RuntimeError: model offline",
        }
        metrics, summary = self._metrics_and_summary([row])
        self.assertIsNone(metrics["scoring"]["average_reliability_score_by_provider"]["grok"])
        self.assertEqual(metrics["scoring"]["unscored_answers_per_provider"]["grok"], 0)
        self.assertEqual(metrics["provider_availability"]["failures"], 1)
        self.assertEqual(
            metrics["provider_availability"]["failure_categories"],
            {"PROVIDER_REQUEST_FAILED": 1},
        )
        # A failure must not be described as "no verifiable claims extracted".
        self.assertNotIn(ANSWER_NOT_SCORED, summary)
        self.assertIn("PROVIDER_REQUEST_FAILED", summary)


class CompareApiTests(unittest.TestCase):
    def test_compare_endpoint_and_validation(self):
        from backend import main

        async def run():
            with patch.object(main.comparison_orchestrator, "compare", return_value={"models": [], "ranking": []}) as compare:
                output = await main.compare_answers(main.CompareRequest(question="A question"))
            self.assertEqual(compare.call_args.args[0], "A question")
            return output

        self.assertEqual(asyncio.run(run())["models"], [])
        with self.assertRaises(Exception):
            main.CompareRequest(question="")


if __name__ == "__main__":
    unittest.main()

