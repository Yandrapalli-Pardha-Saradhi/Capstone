"""End-to-end evaluation harness for the ClearCompare comparison pipeline.

What this is
------------
An additive, read-only measurement harness. It does NOT re-implement the
pipeline: it imports the exact orchestrator instance that the FastAPI
``POST /compare`` endpoint uses (``backend.main.comparison_orchestrator``) and
records that application's real output. It never recomputes a value the
application already provides.

What this is not
----------------
- It does not modify any runtime / application / frontend / test file.
- It does not invent questions, answers, or ground-truth labels.
- It reports no "accuracy" number, because no ground-truth labels exist.
  The application's own ``accuracy_score`` field is recorded verbatim but is
  an internal claim-mix heuristic, not ground-truth accuracy.

Usage
-----
    python -m evaluate.run_evaluation --validate        # wiring check, no provider calls
    python -m evaluate.run_evaluation --limit 1         # one-question smoke test
    python -m evaluate.run_evaluation                   # whole dataset

    python evaluate/run_evaluation.py                   # direct-script form also works

Outputs (previous runs are never overwritten)
---------------------------------------------
    evaluate/results/<run_id>.json           raw machine-readable record
    evaluate/results/<run_id>_summary.md     human-readable summary
    evaluate/results/<run_id>_applog.txt     captured stdout of the application
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import threading
import time
import traceback
from collections import Counter, defaultdict
from contextlib import nullcontext, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlparse

HARNESS_NAME = "clearcompare-end-to-end-evaluation"
HARNESS_VERSION = "1.0.0"

EVALUATE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = EVALUATE_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    # Allows the direct-script form (``python evaluate/run_evaluation.py``)
    # as well as the module form, without touching any application file.
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.main import comparison_orchestrator  # noqa: E402  (the app's own wired instance)
from backend.model_comparison.orchestrator import (  # noqa: E402
    _provider_error_category,
)

DEFAULT_DATASET = EVALUATE_DIR / "dataset.jsonl"
DEFAULT_OUTPUT_DIR = EVALUATE_DIR / "results"

# Fields the application's scoring layer returns. Recorded verbatim.
SCORE_FIELDS = (
    "accuracy_score",
    "evidence_score",
    "confidence_score",
    "overall_score",
    "total_claims",
    "true_claims",
    "false_claims",
    "uncertain_claims",
    "average_confidence",
    "evidence_coverage",
    "source_count",
    "scorable",
    "scoring_explanation",
)

# Field-name note surfaced in every report so nobody mistakes the app's
# internal heuristic for measured accuracy.
ACCURACY_SCORE_CAVEAT = (
    "accuracy_score is the application's internal claim-mix heuristic "
    "(TRUE + 0.20*UNCERTAIN - FALSE)/total, NOT ground-truth accuracy."
)

GROUND_TRUTH_NOT_MEASURED = (
    "Accuracy: not measured because no ground-truth labels are available."
)

# Used when the dataset DOES carry ground-truth labels. The harness still does
# not compute an automatic accuracy figure: verdict_expectation is reviewed
# against the recorded claims rather than scored here.
GROUND_TRUTH_LABELS_PRESENT = (
    "Accuracy: not scored automatically by this harness. Ground-truth labels "
    "are present, so verdict_expectation can be reviewed against the recorded "
    "claims per provider; no automatic accuracy figure is claimed."
)

SCORE_BANDS = ((0.0, 20.0), (20.0, 40.0), (40.0, 60.0), (60.0, 80.0), (80.0, 100.0))

# Shown instead of a number when an answer produced no measurement at all.
ANSWER_NOT_SCORED = "n/a (no verifiable claims extracted)"


def answer_is_scorable(scores: Dict[str, Any]) -> bool:
    """Whether a recorded answer carries a measured score, not a placeholder.

    ``score_verified_answer`` cannot score an answer with no extracted claims
    and returns numeric 0.0 placeholders for it, which must not be averaged as
    "the worst possible score". Artifacts recorded before the ``scorable`` flag
    existed are handled through ``total_claims``, and a provider failure that
    recorded no scores is not scorable either.
    """
    if not isinstance(scores, dict) or not scores:
        return False
    if scores.get("scorable") is False:
        return False
    total_claims = scores.get("total_claims")
    if isinstance(total_claims, int) and not isinstance(total_claims, bool):
        return total_claims > 0
    # No claim count recorded at all: a provider failure never produced a
    # measurement, so there is nothing to average either.
    return isinstance(scores.get("overall_score"), (int, float))



def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def safe_text(value: Any) -> str:
    """Make any dynamic value printable on a legacy cp1252 console."""
    return str(value).encode("ascii", "backslashreplace").decode("ascii")


def exclusive_path(path: Path) -> Path:
    """Return a path that does not exist yet; never overwrite a previous run."""
    if not path.exists():
        return path
    index = 2
    while True:
        candidate = path.with_name(f"{path.stem}_{index}{path.suffix}")
        if not candidate.exists():
            return candidate
        index += 1


def sha256_of_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def provider_configuration() -> List[Dict[str, Any]]:
    """Record the provider wiring exactly as the application defines it.

    Names/keys/functions are read from the live orchestrator instance; nothing
    is hard-coded or renamed here.
    """
    configuration: List[Dict[str, Any]] = []
    for definition in getattr(comparison_orchestrator, "models", []):
        runner = getattr(definition, "generate", None)
        configuration.append({
            "provider_id": getattr(definition, "key", None),
            "provider_name": getattr(definition, "name", None),
            "runner_function": getattr(runner, "__name__", None),
            "runner_module": getattr(runner, "__module__", None),
        })
    return configuration


def provider_diagnostics() -> Dict[str, Any]:
    """Backend model ids for reproducibility (diagnostic only).

    These are read from the application's own client module. They do not rename
    any provider and are never presented as a UI provider name.
    """
    try:
        from backend import llm_clients

        return {
            "gpt_backend_model": getattr(llm_clients, "GROQ_MODEL", None),
            "gemini_backend_model": getattr(llm_clients, "GEMINI_MODEL", None),
            "gemini_quota_fallback_model": getattr(llm_clients, "GEMINI_FALLBACK_MODEL", None),
            "grok_backend_model": getattr(llm_clients, "OPENROUTER_MODEL", None) or None,
            "grok_backend_base_url": getattr(llm_clients, "OPENROUTER_BASE_URL", None),
            "note": (
                "Backend model ids are recorded for run-to-run reproducibility only. "
                "Provider ids and names are unchanged and are not renamed here."
            ),
        }
    except Exception as error:  # pragma: no cover - diagnostics must never break a run
        return {"unavailable": f"{type(error).__name__}: {error}"}


def normalise_dataset_case(payload: Any, line_number: int, path: Path) -> Dict[str, Any]:
    """Validate one dataset line. Questions must already exist; none are invented."""
    if not isinstance(payload, dict):
        raise ValueError(f"{path}:{line_number} is not a JSON object")
    test_id = payload.get("id")
    question = payload.get("question")
    if not isinstance(test_id, str) or not test_id.strip():
        raise ValueError(f"{path}:{line_number} is missing a non-empty 'id'")
    if not isinstance(question, str) or not question.strip():
        raise ValueError(f"{path}:{line_number} ({test_id}) is missing a non-empty 'question'")
    return {
        "id": test_id.strip(),
        "question": question.strip(),
        "source": payload.get("source"),
        "ground_truth": payload.get("ground_truth"),
    }


def load_dataset(path: Path, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Evaluation dataset not found: {path}")
    cases: List[Dict[str, Any]] = []
    seen = set()
    with path.open("r", encoding="utf-8") as handle:
        for line_number, raw in enumerate(handle, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            case = normalise_dataset_case(json.loads(line), line_number, path)
            if case["id"] in seen:
                raise ValueError(f"{path}:{line_number} duplicates id '{case['id']}'")
            seen.add(case["id"])
            cases.append(case)
    if not cases:
        raise ValueError(f"Evaluation dataset is empty: {path}")
    if limit is not None and limit > 0:
        cases = cases[:limit]
    return cases


class HarnessTimeout(RuntimeError):
    """Raised when a question exceeds the harness wait budget."""


def call_with_wait_budget(func: Callable[[], Any], seconds: float) -> Any:
    """Wait at most ``seconds`` for ``func`` using a daemon worker.

    A daemon worker is deliberate: an abandoned in-flight provider/retrieval
    call cannot block interpreter exit, and Python cannot forcibly cancel it.
    """
    if not seconds or seconds <= 0:
        return func()
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["value"] = func()
        except BaseException as error:  # noqa: BLE001 - re-raised in the caller
            box["error"] = error

    worker = threading.Thread(target=target, daemon=True, name="cc-eval-question")
    worker.start()
    worker.join(seconds)
    if worker.is_alive():
        raise HarnessTimeout(
            f"Question exceeded the harness wait budget of {seconds:g}s. "
            "The application call was abandoned (it may still be running)."
        )
    if "error" in box:
        raise box["error"]
    return box.get("value")


def project_claim(claim: Any) -> Dict[str, Any]:
    """Verbatim per-claim record using the application's own field values."""
    if not isinstance(claim, dict):
        return {"raw": claim}
    return {
        "claim_id": claim.get("claim_id"),
        "claim": claim.get("claim"),
        "verdict": claim.get("verdict"),
        "confidence": claim.get("confidence"),
        "evidence": claim.get("evidence") or [],
        "supporting_source_count": len(claim.get("supporting_sources") or []),
        "contradicting_source_count": len(claim.get("contradicting_sources") or []),
        "retrieval_status": claim.get("retrieval_status"),
        "retrieval_telemetry": claim.get("retrieval_telemetry") or {},
        "errors": claim.get("errors") or [],
        "queries": claim.get("queries") or [],
    }


def project_provider(model: Any) -> Dict[str, Any]:
    """Field-selection projection of one provider's application output.

    Nothing is recomputed: every value is read from the application's result.
    """
    if not isinstance(model, dict):
        return {"raw": model}
    claims = model.get("claims") or []
    return {
        "provider_id": model.get("model_key"),
        "provider_name": model.get("model"),
        "status": model.get("status"),
        "verification_status": model.get("verification_status"),
        "error_category": model.get("error_category"),
        "error": model.get("error"),
        "answer": model.get("answer"),
        "answer_characters": len(model.get("answer") or ""),
        "rank": model.get("rank"),
        "claim_count": len(claims),
        "claims": [project_claim(claim) for claim in claims],
        "overall": model.get("overall") or {},
        "application_scores": {field: model.get(field) for field in SCORE_FIELDS},
        "verified_response": model.get("verified_response"),
    }


def run_one_case(
    case: Dict[str, Any],
    wait_budget: float,
    app_log_handle: Optional[Any],
) -> Dict[str, Any]:
    """Call the application's own comparison entry point for one question."""
    record: Dict[str, Any] = {
        "test_id": case["id"],
        "question": case["question"],
        "question_source": case.get("source"),
        "ground_truth_available": case.get("ground_truth") is not None,
        "timestamp_utc": utc_now(),
    }
    stream = app_log_handle if app_log_handle is not None else None
    started = time.perf_counter()
    try:
        with (redirect_stdout(stream) if stream is not None else nullcontext()):
            output = call_with_wait_budget(
                lambda: comparison_orchestrator.compare(case["question"]),
                wait_budget,
            )
    except HarnessTimeout as error:
        record.update({
            "status": "HARNESS_WAIT_BUDGET_EXCEEDED",
            "error_category": "HARNESS_WAIT_BUDGET_EXCEEDED",
            "error": str(error),
            "application_output": None,
            "providers": [],
        })
    except Exception as error:  # noqa: BLE001 - recorded, never fatal
        record.update({
            "status": "PIPELINE_ERROR",
            "error_category": _provider_error_category(error),
            "error": f"{type(error).__name__}: {error}",
            "traceback": traceback.format_exc(),
            "application_output": None,
            "providers": [],
        })
    else:
        record.update({
            "status": "COMPLETED",
            "error_category": None,
            "error": None,
            "application_output": output,
            "providers": [project_provider(model) for model in (output.get("models") or [])],
        })
        record["provider_statuses"] = {
            provider.get("provider_id"): provider.get("status") for provider in record["providers"]
        }
    record["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    return record


def _mean(values: Iterable[float]) -> Optional[float]:
    values = list(values)
    return round(statistics.fmean(values), 4) if values else None


def _empty_claim_stats() -> Dict[str, int]:
    return {"total": 0, "verified_true": 0, "contradicted_false": 0, "uncertain": 0, "uncertain_provider_blocked": 0, "uncertain_other": 0}


def compute_metrics(records: List[Dict[str, Any]], provider_config: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Derive only the metrics the recorded application output can support."""
    provider_ids = [item.get("provider_id") for item in provider_config]

    availability: Dict[str, Dict[str, int]] = {
        pid: {"attempts": 0, "successful_responses": 0, "failures": 0} for pid in provider_ids
    }
    claim_stats: Dict[str, Dict[str, int]] = {pid: _empty_claim_stats() for pid in provider_ids}
    reliability: Dict[str, List[float]] = {pid: [] for pid in provider_ids}
    unscored: Dict[str, int] = {pid: 0 for pid in provider_ids}

    failure_categories: Counter = Counter()
    confidences: List[float] = []
    coverage_fractions: List[float] = []
    evidence_scores: List[float] = []
    source_counts: List[int] = []
    tiers: Counter = Counter()
    domains: Counter = Counter()
    retrieval_statuses: Counter = Counter()
    first_place: Counter = Counter()
    question_statuses: Counter = Counter()
    elapsed: List[float] = []

    total_attempts = 0
    successful_responses = 0
    failures = 0
    questions_completed = 0
    questions_partial = 0
    questions_failed = 0

    for record in records:
        question_statuses[str(record.get("status"))] += 1
        if isinstance(record.get("elapsed_seconds"), (int, float)):
            elapsed.append(float(record["elapsed_seconds"]))

        providers = record.get("providers") or []
        verified = [item for item in providers if item.get("status") == "verified"]
        unverified = [item for item in providers if item.get("status") != "verified"]
        if not verified:
            questions_failed += 1
        elif unverified:
            questions_partial += 1
        else:
            questions_completed += 1

        output = record.get("application_output") or {}
        ranking = output.get("ranking") or []
        if ranking:
            winner = ranking[0] or {}
            first_place[str(winner.get("model_key") or winner.get("model"))] += 1

        for provider in providers:
            pid = provider.get("provider_id")
            bucket = availability.setdefault(
                pid, {"attempts": 0, "successful_responses": 0, "failures": 0}
            )
            bucket["attempts"] += 1
            total_attempts += 1

            if provider.get("status") != "verified":
                bucket["failures"] += 1
                failures += 1
                failure_categories[str(provider.get("error_category") or "UNCATEGORISED")] += 1
                continue

            bucket["successful_responses"] += 1
            successful_responses += 1
            stats = claim_stats.setdefault(pid, _empty_claim_stats())

            for claim in provider.get("claims") or []:
                stats["total"] += 1
                verdict = claim.get("verdict")
                if verdict == "TRUE":
                    stats["verified_true"] += 1
                elif verdict == "FALSE":
                    stats["contradicted_false"] += 1
                else:
                    stats["uncertain"] += 1
                    if claim.get("retrieval_status") == "PROVIDER_BLOCKED":
                        stats["uncertain_provider_blocked"] += 1
                    else:
                        stats["uncertain_other"] += 1
                if isinstance(claim.get("confidence"), (int, float)):
                    confidences.append(float(claim["confidence"]))
                retrieval_statuses[str(claim.get("retrieval_status") or "UNKNOWN")] += 1
                for item in claim.get("evidence") or []:
                    tiers[str(item.get("source_quality_tier") or "UNKNOWN")] += 1
                    host = urlparse(str(item.get("url") or "")).hostname
                    if host:
                        domains[host.lower()] += 1

            scores = provider.get("application_scores") or {}
            if not answer_is_scorable(scores):
                # A verified answer with no extracted claims produced no
                # measurement at all: its 0.0 placeholders must not be averaged
                # in as the worst possible score. Provider failures already
                # left the loop above and are counted under availability.
                unscored[pid] = unscored.get(pid, 0) + 1
            else:
                if isinstance(scores.get("evidence_coverage"), (int, float)):
                    coverage_fractions.append(float(scores["evidence_coverage"]))
                if isinstance(scores.get("evidence_score"), (int, float)):
                    evidence_scores.append(float(scores["evidence_score"]))
                if isinstance(scores.get("source_count"), int):
                    source_counts.append(int(scores["source_count"]))
                if isinstance(scores.get("overall_score"), (int, float)):
                    reliability.setdefault(pid, []).append(float(scores["overall_score"]))

    all_overall = [value for values in reliability.values() for value in values]
    histogram = {f"{low:g}-{high:g}": 0 for low, high in SCORE_BANDS}
    for value in all_overall:
        for low, high in SCORE_BANDS:
            if low <= value < high:
                histogram[f"{low:g}-{high:g}"] += 1
                break
        else:
            histogram[f"{SCORE_BANDS[-1][0]:g}-{SCORE_BANDS[-1][1]:g}"] += 1

    labelled = [record for record in records if record.get("ground_truth_available")]

    return {
        "provider_availability": {
            "total_attempts": total_attempts,
            "successful_responses": successful_responses,
            "failures": failures,
            "failure_categories": dict(sorted(failure_categories.items())),
            "per_provider": {
                pid: dict(sorted(availability.get(pid, {}).items())) for pid in provider_ids
            },
        },
        "claim_statistics": {
            "total_claims_in_verified_answers": sum(item["total"] for item in claim_stats.values()),
            "verified_true": sum(item["verified_true"] for item in claim_stats.values()),
            "contradicted_false": sum(item["contradicted_false"] for item in claim_stats.values()),
            "uncertain": sum(item["uncertain"] for item in claim_stats.values()),
            "average_confidence_0_to_1": _mean(confidences),
            "per_provider": {
                pid: dict(sorted(claim_stats.get(pid, {}).items())) for pid in provider_ids
            },
        },
        "evidence": {
            "average_evidence_coverage_0_to_1": _mean(coverage_fractions),
            "average_evidence_score_0_to_100": _mean(evidence_scores),
            "total_sources_retained": sum(source_counts),
            "average_sources_per_verified_answer": _mean(source_counts),
            "source_quality_tier_distribution": dict(tiers.most_common()),
            "top_source_domains": dict(domains.most_common(15)),
            "claim_retrieval_status_distribution": dict(retrieval_statuses.most_common()),
        },
        "scoring": {
            "average_reliability_score_by_provider": {
                pid: _mean(reliability.get(pid, [])) for pid in provider_ids
            },
            "scored_answers_per_provider": {
                pid: len(reliability.get(pid, [])) for pid in provider_ids
            },
            "unscored_answers_per_provider": {
                pid: unscored.get(pid, 0) for pid in provider_ids
            },
            "reliability_score_distribution": {
                "count": len(all_overall),
                "min": round(min(all_overall), 4) if all_overall else None,
                "max": round(max(all_overall), 4) if all_overall else None,
                "mean": _mean(all_overall),
                "median": round(statistics.median(all_overall), 4) if all_overall else None,
                "histogram_0_to_100": histogram,
            },
            "ranking_frequency_first_place": dict(first_place.most_common()),
        },
        "pipeline_reliability": {
            "questions_attempted": len(records),
            "questions_successfully_processed": questions_completed,
            "questions_with_partial_provider_failures": questions_partial,
            "questions_completely_failed": questions_failed,
            "question_status_counts": dict(question_statuses.most_common()),
            "total_seconds": round(sum(elapsed), 3) if elapsed else None,
            "average_seconds_per_question": _mean(elapsed),
        },
        "ground_truth": {
            "questions_total": len(records),
            "questions_with_ground_truth_labels": len(labelled),
            "accuracy": None,
            "factual_correctness": None,
            "calibration": None,
            "note": (
                GROUND_TRUTH_LABELS_PRESENT if labelled else GROUND_TRUTH_NOT_MEASURED
            ),
            "caveat": ACCURACY_SCORE_CAVEAT,
        },
    }


def _fmt(value: Any) -> str:
    return "n/a" if value is None else str(value)


def render_summary(
    run_id: str,
    records: List[Dict[str, Any]],
    metrics: Dict[str, Any],
    provider_config: List[Dict[str, Any]],
    metadata: Dict[str, Any],
) -> str:
    """Render a human-readable summary of one finished run."""
    lines: List[str] = []
    add = lines.append

    add(f"# ClearCompare end-to-end evaluation - {run_id}")
    add("")
    add(f"- Harness: `{HARNESS_NAME}` v{HARNESS_VERSION}")
    add(f"- Started (UTC): {_fmt(metadata.get('started_utc'))}")
    add(f"- Finished (UTC): {_fmt(metadata.get('finished_utc'))}")
    add(f"- Questions attempted: {len(records)}")
    add(f"- Dataset: `{_fmt(metadata.get('dataset_path'))}`")
    add(f"- Dataset sha256: `{_fmt(metadata.get('dataset_sha256'))}`")
    add(f"- Entry point: `{_fmt(metadata.get('entry_point'))}`")
    add("- Runtime/application files changed by this harness: NONE")
    add("")

    add("## Provider configuration (as wired by the application)")
    add("")
    add("| Provider id | Provider name | Runner function |")
    add("| --- | --- | --- |")
    for item in provider_config:
        add(f"| {_fmt(item.get('provider_id'))} | {_fmt(item.get('provider_name'))} | "
            f"`{_fmt(item.get('runner_function'))}` |")
    add("")

    add("## Per-question result")
    add("")
    add("| Test id | Status | Provider | Provider status | Claims T/F/U | "
        "Reliability score | Rank | Error category | Verification status | Retrieval note |")
    add("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for record in records:
        providers = record.get("providers") or []
        if not providers:
            add(f"| {record['test_id']} | {record.get('status')} | - | - | - | - | - | "
                f"{_fmt(record.get('error_category'))} | - | - |")
            continue
        for provider in providers:
            scores = provider.get("application_scores") or {}
            mix = (f"{_fmt(scores.get('true_claims'))}/"
                   f"{_fmt(scores.get('false_claims'))}/"
                   f"{_fmt(scores.get('uncertain_claims'))}")
            claims = provider.get("claims") or []
            blocked_claims = sum(
                1 for claim in claims
                if isinstance(claim, dict) and claim.get("retrieval_status") == "PROVIDER_BLOCKED"
            )
            verification_status = provider.get("verification_status") or (
                "PROVIDER_BLOCKED" if claims and blocked_claims == len(claims) else "COMPLETED"
            )
            retrieval_note = (
                f"provider-blocked {blocked_claims}/{len(claims)} claims; "
                "UNCERTAIN means no evidence retrieved, not disproven"
                if blocked_claims else ""
            )
            reliability_display = (
                ANSWER_NOT_SCORED
                if provider.get("status") == "verified" and not answer_is_scorable(scores)
                else _fmt(scores.get("overall_score"))
            )
            add(
                f"| {record['test_id']} | {record.get('status')} | "
                f"{_fmt(provider.get('provider_name'))} | {_fmt(provider.get('status'))} | {mix} | "
                f"{reliability_display} | {_fmt(provider.get('rank'))} | "
                f"{_fmt(provider.get('error_category'))} | {_fmt(verification_status)} | "
                f"{retrieval_note} |"
            )
    add("")

    availability = metrics["provider_availability"]
    add("## A. Provider availability")
    add("")
    add(f"- Total attempts: {availability['total_attempts']}")
    add(f"- Successful responses: {availability['successful_responses']}")
    add(f"- Failures: {availability['failures']}")
    add(f"- Failure categories: {availability['failure_categories'] or 'none'}")
    add("")
    add("| Provider id | Attempts | Successful | Failures |")
    add("| --- | --- | --- | --- |")
    for pid, bucket in availability["per_provider"].items():
        add(f"| {pid} | {bucket.get('attempts')} | {bucket.get('successful_responses')} | "
            f"{bucket.get('failures')} |")
    add("")

    claims = metrics["claim_statistics"]
    add("## B. Claim statistics")
    add("")
    add(f"- Total claims in verified answers: {claims['total_claims_in_verified_answers']}")
    add(f"- Verified (TRUE): {claims['verified_true']}")
    add(f"- Contradicted (FALSE): {claims['contradicted_false']}")
    add(f"- Uncertain: {claims['uncertain']}")
    add(f"- Uncertain due to provider-blocked retrieval (UNCERTAIN + PROVIDER_BLOCKED): "
        f"{sum(item.get('uncertain_provider_blocked', 0) for item in claims['per_provider'].values())}")
    add(f"- Uncertain for other reasons: "
        f"{sum(item.get('uncertain_other', 0) for item in claims['per_provider'].values())}")
    add(f"- Average confidence (0-1): {_fmt(claims['average_confidence_0_to_1'])}")
    add("")

    evidence = metrics["evidence"]
    add("## C. Evidence")
    add("")
    add(f"- Average evidence coverage (0-1): {_fmt(evidence['average_evidence_coverage_0_to_1'])}")
    add(f"- Average evidence score (0-100): {_fmt(evidence['average_evidence_score_0_to_100'])}")
    add(f"- Total sources retained: {evidence['total_sources_retained']}")
    add(f"- Average sources per verified answer: "
        f"{_fmt(evidence['average_sources_per_verified_answer'])}")
    add(f"- Source-quality tier distribution: "
        f"{evidence['source_quality_tier_distribution'] or 'none'}")
    add(f"- Claim retrieval-status distribution: "
        f"{evidence['claim_retrieval_status_distribution'] or 'none'}")
    if evidence['claim_retrieval_status_distribution'].get('PROVIDER_BLOCKED'):
        add(f"- Note: {evidence['claim_retrieval_status_distribution']['PROVIDER_BLOCKED']} "
            f"claim(s) could not retrieve evidence because all providers failed "
            f"(PROVIDER_BLOCKED). Their UNCERTAIN verdicts are not factual judgments.")
    add(f"- Top source domains: {evidence['top_source_domains'] or 'none'}")
    add("")

    scoring = metrics["scoring"]
    add("## D. Scoring")
    add("")
    add(f"- Average reliability score by provider: "
        f"{scoring['average_reliability_score_by_provider']}")
    add(f"- Scored answers per provider: {scoring['scored_answers_per_provider']}")
    add(f"- Unscored answers per provider (verified but no verifiable claim was "
        f"extracted): {scoring['unscored_answers_per_provider']}")
    add("  Unscored answers are excluded from every average above; the 0.0 "
        "placeholders they carry mean 'not measured', not a score of zero. "
        "Provider failures are reported under provider availability instead.")
    distribution = scoring["reliability_score_distribution"]
    add(f"- Reliability score distribution: count={distribution['count']}, "
        f"min={_fmt(distribution['min'])}, max={_fmt(distribution['max'])}, "
        f"mean={_fmt(distribution['mean'])}, median={_fmt(distribution['median'])}")
    add(f"- Histogram (0-100): {distribution['histogram_0_to_100']}")
    add(f"- Ranking frequency (first place): "
        f"{scoring['ranking_frequency_first_place'] or 'none'}")
    add("")

    pipeline = metrics["pipeline_reliability"]
    add("## E. Pipeline reliability")
    add("")
    add(f"- Questions attempted: {pipeline['questions_attempted']}")
    add(f"- Questions successfully processed: {pipeline['questions_successfully_processed']}")
    add(f"- Questions with partial provider failures: "
        f"{pipeline['questions_with_partial_provider_failures']}")
    add(f"- Questions completely failed: {pipeline['questions_completely_failed']}")
    add(f"- Question status counts: {pipeline['question_status_counts']}")
    add(f"- Total seconds: {_fmt(pipeline['total_seconds'])}")
    add(f"- Average seconds per question: {_fmt(pipeline['average_seconds_per_question'])}")
    add("")

    ground_truth = metrics["ground_truth"]
    add("## Ground truth")
    add("")
    add(f"- Questions total: {ground_truth['questions_total']}")
    add(f"- Questions with ground-truth labels: "
        f"{ground_truth['questions_with_ground_truth_labels']}")
    add(f"- Accuracy: {_fmt(ground_truth['accuracy'])}")
    add(f"- Factual correctness: {_fmt(ground_truth['factual_correctness'])}")
    add(f"- Calibration: {_fmt(ground_truth['calibration'])}")
    add("")
    add(f"**{ground_truth['note']}**")
    add("")
    add(f"Note: {ACCURACY_SCORE_CAVEAT}")
    add("")
    return "\n".join(lines)


ENTRY_POINT = "backend.main.comparison_orchestrator.compare (same object served by POST /compare)"


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run the ClearCompare end-to-end evaluation harness. It calls the "
            "application's own comparison entry point and records its output."
        )
    )
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET),
                        help="JSONL dataset of {id, question} cases.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR),
                        help="Directory for result artifacts (never overwritten).")
    parser.add_argument("--limit", type=int, default=0,
                        help="Run only the first N questions (0 = all).")
    parser.add_argument("--question-timeout", type=float, default=300.0, dest="question_timeout",
                        help="Harness wait budget in seconds per question (0 disables the budget).")
    parser.add_argument("--on-timeout", choices=("stop", "continue"), default="stop",
                        help="What to do when the wait budget is exceeded (default: stop).")
    parser.add_argument("--no-app-log", action="store_true",
                        help="Do not capture the application's stdout into a log artifact.")
    parser.add_argument("--validate", action="store_true",
                        help="Validate dataset and wiring only; make no provider calls and write nothing.")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="backslashreplace")
        except Exception:  # pragma: no cover - non-reconfigurable stream
            pass

    args = parse_args(argv)
    dataset_path = Path(args.dataset).resolve()
    output_dir = Path(args.output_dir).resolve()

    provider_config = provider_configuration()
    cases = load_dataset(dataset_path, args.limit or None)

    print(f"Harness     : {HARNESS_NAME} v{HARNESS_VERSION}")
    print(f"Entry point : {ENTRY_POINT}")
    print(f"Dataset     : {safe_text(dataset_path)} ({len(cases)} question(s))")
    print("Providers   :")
    for item in provider_config:
        print(f"  - {safe_text(item.get('provider_id'))} | name={safe_text(item.get('provider_name'))} "
              f"| runner={safe_text(item.get('runner_function'))}")

    if args.validate:
        print("[validate] Dataset and provider wiring are usable. No provider calls made, nothing written.")
        return 0

    dataset_sha256 = sha256_of_file(dataset_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    run_id = new_run_id()
    json_path = exclusive_path(output_dir / f"{run_id}.json")
    summary_path = exclusive_path(output_dir / f"{json_path.stem}_summary.md")
    app_log_path = None if args.no_app_log else exclusive_path(
        output_dir / f"{json_path.stem}_applog.txt"
    )

    metadata: Dict[str, Any] = {
        "harness": HARNESS_NAME,
        "harness_version": HARNESS_VERSION,
        "run_id": run_id,
        "started_utc": utc_now(),
        "entry_point": ENTRY_POINT,
        "dataset_path": str(dataset_path),
        "dataset_sha256": dataset_sha256,
        "questions_requested": len(cases),
        "question_timeout_seconds": args.question_timeout,
        "on_timeout": args.on_timeout,
        "argv": list(sys.argv[1:]),
        "python_version": sys.version.split()[0],
    }

    records: List[Dict[str, Any]] = []
    app_log_handle = app_log_path.open("a", encoding="utf-8") if app_log_path else None
    try:
        for index, case in enumerate(cases, start=1):
            print(f"[{index}/{len(cases)}] {safe_text(case['id'])}: {safe_text(case['question'])}")
            record = run_one_case(case, args.question_timeout, app_log_handle)
            records.append(record)
            print(f"    status={record.get('status')} elapsed={record.get('elapsed_seconds')}s")
            for provider in record.get("providers") or []:
                scores = provider.get("application_scores") or {}
                claims = provider.get("claims") or []
                blocked_claims = sum(
                    1 for claim in claims
                    if isinstance(claim, dict) and claim.get("retrieval_status") == "PROVIDER_BLOCKED"
                )
                print(
                    f"    - {safe_text(provider.get('provider_id'))}: {provider.get('status')} "
                    f"claims={provider.get('claim_count')} "
                    f"T/F/U={scores.get('true_claims')}/{scores.get('false_claims')}/"
                    f"{scores.get('uncertain_claims')} "
                    f"score={scores.get('overall_score')} rank={provider.get('rank')} "
                    f"verification_status={safe_text(provider.get('verification_status'))} "
                    f"provider_blocked_claims={blocked_claims} "
                    f"error={safe_text(provider.get('error_category'))}"
                )
            if app_log_handle is not None:
                app_log_handle.flush()
            if record.get("status") == "HARNESS_WAIT_BUDGET_EXCEEDED" and args.on_timeout == "stop":
                print("    Stopping: a question exceeded the wait budget (--on-timeout stop). "
                      "The abandoned application call may still be running.")
                break
    finally:
        if app_log_handle is not None:
            app_log_handle.close()

    metadata["finished_utc"] = utc_now()
    metadata["questions_recorded"] = len(records)
    metrics = compute_metrics(records, provider_config)

    payload = {
        "run_metadata": metadata,
        "provider_configuration": provider_config,
        "provider_diagnostics": provider_diagnostics(),
        "dataset": {
            "path": str(dataset_path),
            "sha256": dataset_sha256,
            "questions": [
                {
                    "id": case["id"],
                    "question": case["question"],
                    "source": case.get("source"),
                    "ground_truth": case.get("ground_truth"),
                }
                for case in cases
            ],
        },
        "metrics": metrics,
        "cases": records,
        "artifacts": {
            "summary": str(summary_path),
            "application_log": str(app_log_path) if app_log_path else None,
        },
    }

    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")
    summary_path.write_text(
        render_summary(run_id, records, metrics, provider_config, metadata),
        encoding="utf-8",
    )

    print("")
    print(f"Raw results : {safe_text(json_path)}")
    print(f"Summary     : {safe_text(summary_path)}")
    if app_log_path is not None:
        print(f"App log     : {safe_text(app_log_path)}")
    print(f"Ground truth: {metrics['ground_truth']['note']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

