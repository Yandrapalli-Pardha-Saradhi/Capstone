"""Research harness: executes benchmark questions under Conditions A, B, C.

Conditions
----------
``A``  one provider, raw answer only (no pipeline, no retrieval).
``B``  GPT + Gemini + Grok, raw answers only.
``C``  the existing ``comparison_orchestrator.compare()`` entry point - the
       full ClearCompare pipeline (generation + claim extraction + evidence
       retrieval + verification).

Every output record carries ``run_id``, ``condition``, ``question_id``,
``provider``, ``raw_answer``, ``status`` and ``latency_s``.  Condition C
additionally preserves extracted claims, verdicts, evidence and retrieval
information (``extracted_claims``, ``retrieval_summary``, and the complete
``pipeline_output``).

Safety
------
* ``--dry-run`` validates the frozen benchmark and prints the execution plan
  without importing the application or contacting any provider.
* This module never modifies application files; provider runners and the
  orchestrator are imported lazily and only when a real run is requested.
* Scoring is separate: see ``python -m evaluate.research_scorer``.

Usage
-----
    python -m evaluate.research_harness --help
    python -m evaluate.research_harness --dry-run --condition all
    python -m evaluate.research_harness --condition A --provider gpt --limit 1
    python -m evaluate.research_harness --condition B
    python -m evaluate.research_harness --condition C

Outputs (existing run directories are never overwritten)
---------------------------------------------------------
    evaluate/research_runs/<run_id>/A.json   Condition A records
    evaluate/research_runs/<run_id>/B.json   Condition B records
    evaluate/research_runs/<run_id>/C.json   Condition C records
    evaluate/research_runs/<run_id>/manifest.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

HARNESS_NAME = "clearcompare-research-harness"
HARNESS_VERSION = "1.0.0"

EVALUATE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = EVALUATE_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    # Allows the direct-script form as well as the module form, without
    # touching any application file.
    sys.path.insert(0, str(PROJECT_ROOT))

DEFAULT_DATASET = EVALUATE_DIR / "research_benchmark" / "dataset.jsonl"
DEFAULT_OUTPUT_DIR = EVALUATE_DIR / "research_runs"

# Integrity anchor for the frozen benchmark (see research_benchmark/README).
FROZEN_BENCHMARK_SHA256 = (
    "93C12F5168A99A78378A8C2648553CA090BDF5C1EBB450AB53FADD3306C577AD"
)

CONDITIONS = ("A", "B", "C")
RAW_PROVIDERS = ("gpt", "gemini", "grok")
CONDITION_A_DEFAULT_PROVIDER = "gpt"
CONDITION_B_PROVIDERS = RAW_PROVIDERS
CONDITION_C_ENTRY_POINT = "backend.main.comparison_orchestrator.compare"

RECORD_FIELDS = (
    "run_id",
    "condition",
    "question_id",
    "provider",
    "raw_answer",
    "status",
    "latency_s",
)

CONDITION_C_EXTRA_FIELDS = (
    "extracted_claims",
    "retrieval_summary",
    "pipeline_output",
)

_RAW_RUNNER_NAMES = {
    "gpt": "ask_gpt",
    "gemini": "ask_gemini",
    "grok": "ask_grok",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _new_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def _resolve_raw_runner(provider: str) -> Callable[[str], str]:
    """Lazily resolve a raw-answer provider runner from the application.

    Imported only when a real (non-dry-run) execution is requested.
    """
    if provider not in _RAW_RUNNER_NAMES:
        raise ValueError(
            f"Unknown provider {provider!r}; expected one of "
            f"{sorted(_RAW_RUNNER_NAMES)}"
        )
    from backend import llm_clients  # noqa: PLC0415  (lazy: no app import on --dry-run)

    return getattr(llm_clients, _RAW_RUNNER_NAMES[provider])


def _resolve_compare_fn() -> Callable[[str], Dict[str, Any]]:
    """Lazily resolve the exact orchestrator entry point the app serves."""
    from backend.main import comparison_orchestrator  # noqa: PLC0415

    return comparison_orchestrator.compare


# --------------------------------------------------------------------------------
# Record builders
# --------------------------------------------------------------------------------

def build_raw_record(
    run_id: str,
    condition: str,
    question_id: str,
    question: str,
    provider: str,
    raw_answer: Optional[str],
    status: str,
    latency_s: float,
    error: Optional[str] = None,
) -> Dict[str, Any]:
    """Record schema shared by Conditions A and B."""
    return {
        "run_id": run_id,
        "condition": condition,
        "question_id": question_id,
        "provider": provider,
        "raw_answer": raw_answer,
        "status": status,
        "latency_s": round(latency_s, 4),
        "error": error,
        "question": question,
        "timestamp_utc": _utc_now(),
    }


def _flatten_pipeline_claims(
    pipeline_output: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Flatten every model's extracted claims, preserving verdict/evidence/
    retrieval fields and tagging each claim with its model_key."""
    flattened: List[Dict[str, Any]] = []
    for model_entry in pipeline_output.get("models", []) or []:
        model_key = model_entry.get("model_key")
        model_name = model_entry.get("model")
        for claim in model_entry.get("claims", []) or []:
            flattened.append(
                {
                    "model_key": model_key,
                    "model": model_name,
                    "claim_id": claim.get("claim_id"),
                    "claim": claim.get("claim"),
                    "verdict": claim.get("verdict"),
                    "confidence": claim.get("confidence"),
                    "evidence": claim.get("evidence", []),
                    "supporting_sources": claim.get("supporting_sources", []),
                    "contradicting_sources": claim.get(
                        "contradicting_sources", []
                    ),
                    "retrieval_status": claim.get("retrieval_status"),
                    "retrieval_telemetry": claim.get(
                        "retrieval_telemetry", {}
                    ),
                    "queries": claim.get("queries", []),
                    "errors": claim.get("errors", []),
                }
            )
    return flattened


def _retrieval_summary(pipeline_output: Dict[str, Any]) -> Dict[str, Any]:
    summary: Dict[str, Any] = {}
    for model_entry in pipeline_output.get("models", []) or []:
        claims = model_entry.get("claims", []) or []
        summary[str(model_entry.get("model_key"))] = {
            "model_status": model_entry.get("status"),
            "verification_status": model_entry.get("verification_status"),
            "retrieval_statuses": [
                claim.get("retrieval_status") for claim in claims
            ],
            "claim_count": len(claims),
        }
    return summary


def build_pipeline_record(
    run_id: str,
    question_id: str,
    question: str,
    pipeline_output: Dict[str, Any],
    latency_s: float,
    status: str = "success",
    error: Optional[str] = None,
) -> Dict[str, Any]:
    """Condition C record: same base schema plus full pipeline artefacts."""
    base = build_raw_record(
        run_id=run_id,
        condition="C",
        question_id=question_id,
        question=question,
        provider="clearcompare_pipeline",
        raw_answer=(pipeline_output or {}).get("best_answer"),
        status=status,
        latency_s=latency_s,
        error=error,
    )
    if status == "success" and pipeline_output is not None:
        base["extracted_claims"] = _flatten_pipeline_claims(pipeline_output)
        base["retrieval_summary"] = _retrieval_summary(pipeline_output)
        base["pipeline_output"] = pipeline_output
    else:
        base["extracted_claims"] = []
        base["retrieval_summary"] = {}
        base["pipeline_output"] = None
    return base


# --------------------------------------------------------------------------------
# Condition runners
# --------------------------------------------------------------------------------

def run_condition_a(
    benchmark_records: Sequence[Dict[str, Any]],
    run_id: str,
    provider: str = CONDITION_A_DEFAULT_PROVIDER,
    runner: Optional[Callable[[str], str]] = None,
    sleep_s: float = 0.0,
    condition: str = "A",
) -> List[Dict[str, Any]]:
    """Condition A: single provider, raw answer only."""
    if runner is None:
        runner = _resolve_raw_runner(provider)
    records: List[Dict[str, Any]] = []
    for case in benchmark_records:
        started = time.perf_counter()
        answer: Optional[str] = None
        error: Optional[str] = None
        try:
            answer = runner(case["question"])
            if not isinstance(answer, str) or not answer.strip():
                raise RuntimeError("Provider returned an empty answer")
            status = "success"
            answer = answer.strip()
        except Exception as exc:  # provider failure is recorded, not raised
            status = "error"
            error = f"{type(exc).__name__}: {exc}"
            answer = None
        latency = time.perf_counter() - started
        records.append(
            build_raw_record(
                run_id=run_id,
                condition=condition,
                question_id=case["id"],
                question=case["question"],
                provider=provider,
                raw_answer=answer,
                status=status,
                latency_s=latency,
                error=error,
            )
        )
        if sleep_s:
            time.sleep(sleep_s)
    return records


def run_condition_b(
    benchmark_records: Sequence[Dict[str, Any]],
    run_id: str,
    runners: Optional[Dict[str, Callable[[str], str]]] = None,
    sleep_s: float = 0.0,
) -> List[Dict[str, Any]]:
    """Condition B: GPT + Gemini + Grok, raw answers only."""
    runners = dict(runners or {})
    for provider in CONDITION_B_PROVIDERS:
        if provider not in runners:
            runners[provider] = _resolve_raw_runner(provider)
    records: List[Dict[str, Any]] = []
    for case in benchmark_records:
        for provider in CONDITION_B_PROVIDERS:
            records.extend(
                run_condition_a(
                    benchmark_records=[case],
                    run_id=run_id,
                    provider=provider,
                    runner=runners[provider],
                    sleep_s=sleep_s,
                    condition="B",
                )
            )
    return records


def run_condition_c(
    benchmark_records: Sequence[Dict[str, Any]],
    run_id: str,
    compare_fn: Optional[Callable[[str], Dict[str, Any]]] = None,
    sleep_s: float = 0.0,
) -> List[Dict[str, Any]]:
    """Condition C: existing ClearCompare pipeline via compare()."""
    if compare_fn is None:
        compare_fn = _resolve_compare_fn()
    records: List[Dict[str, Any]] = []
    for case in benchmark_records:
        started = time.perf_counter()
        pipeline_output: Optional[Dict[str, Any]] = None
        error: Optional[str] = None
        try:
            pipeline_output = compare_fn(case["question"])
            if not isinstance(pipeline_output, dict):
                raise RuntimeError("compare() returned a non-dict result")
            status = "success"
        except Exception as exc:
            status = "error"
            error = f"{type(exc).__name__}: {exc}"
        latency = time.perf_counter() - started
        records.append(
            build_pipeline_record(
                run_id=run_id,
                question_id=case["id"],
                question=case["question"],
                pipeline_output=pipeline_output or {},
                latency_s=latency,
                status=status,
                error=error,
            )
        )
        if sleep_s:
            time.sleep(sleep_s)
    return records


# --------------------------------------------------------------------------------
# Output writing
# --------------------------------------------------------------------------------

def write_run_file(
    output_dir: Path,
    run_id: str,
    condition: str,
    records: Sequence[Dict[str, Any]],
    dataset_path: Path,
    started_utc: str,
    dataset_sha256: Optional[str] = None,
) -> Path:
    """Persist one condition's records; existing files are never overwritten."""
    if dataset_sha256 is None:
        from evaluate.research_scorer import benchmark_sha256

        dataset_sha256 = benchmark_sha256(dataset_path)
    run_dir = Path(output_dir) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    target = run_dir / f"{condition}.json"
    if target.exists():
        raise FileExistsError(
            f"Refusing to overwrite existing run file: {target}"
        )
    payload = {
        "harness": HARNESS_NAME,
        "harness_version": HARNESS_VERSION,
        "run_id": run_id,
        "condition": condition,
        "started_utc": started_utc,
        "finished_utc": _utc_now(),
        "dataset_path": str(dataset_path),
        "dataset_sha256": dataset_sha256,
        "record_fields": list(RECORD_FIELDS),
        "records": list(records),
    }
    target.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    manifest_path = run_dir / "manifest.json"
    manifest: Dict[str, Any] = {
        "harness": HARNESS_NAME,
        "harness_version": HARNESS_VERSION,
        "run_id": run_id,
        "dataset_path": str(dataset_path),
        "dataset_sha256": dataset_sha256,
        "files": {},
    }
    if manifest_path.exists():
        try:
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(existing, dict):
                manifest["files"] = existing.get("files", {})
        except json.JSONDecodeError:
            pass
    manifest["files"][condition] = target.name
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return target


# --------------------------------------------------------------------------------
# Dry-run plan
# --------------------------------------------------------------------------------

def build_plan(
    dataset_path: Path,
    conditions: Sequence[str],
    limit: Optional[int],
    provider: str,
    output_dir: Path,
    run_id: str,
    benchmark_records: Sequence[Dict[str, Any]],
    dataset_sha256: str,
) -> Dict[str, Any]:
    """Execution plan for --dry-run: validated, no provider contact."""
    scoped = list(benchmark_records)
    if limit is not None:
        scoped = scoped[:limit]
    question_count = len(scoped)

    condition_plan: Dict[str, Any] = {}
    if "A" in conditions:
        condition_plan["A"] = {
            "providers": [provider],
            "calls": question_count,
            "mode": "raw answer only",
        }
    if "B" in conditions:
        condition_plan["B"] = {
            "providers": list(CONDITION_B_PROVIDERS),
            "calls": question_count * len(CONDITION_B_PROVIDERS),
            "mode": "raw answers only",
        }
    if "C" in conditions:
        condition_plan["C"] = {
            "entry_point": CONDITION_C_ENTRY_POINT,
            "calls": question_count,
            "mode": "full ClearCompare pipeline",
            "preserves": list(CONDITION_C_EXTRA_FIELDS),
        }

    return {
        "harness": HARNESS_NAME,
        "harness_version": HARNESS_VERSION,
        "dry_run": True,
        "run_id": run_id,
        "dataset_path": str(dataset_path),
        "dataset_sha256": dataset_sha256,
        "dataset_records": len(benchmark_records),
        "question_range": (
            f"{scoped[0]['id']}-{scoped[-1]['id']}" if scoped else None
        ),
        "questions_in_scope": question_count,
        "conditions": condition_plan,
        "output_dir": str(Path(output_dir) / run_id),
        "record_fields": list(RECORD_FIELDS),
        "provider_calls_made": False,
        "web_requests_made": False,
        "frozen_benchmark_unchanged": (
            dataset_sha256.upper() == FROZEN_BENCHMARK_SHA256
            if Path(dataset_path) == Path(DEFAULT_DATASET)
            else None
        ),
        "scoring_entry_point": (
            "python -m evaluate.research_scorer "
            f"--run C={Path(output_dir) / run_id / 'C.json'}"
        ),
    }


# --------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------

def _normalise_conditions(raw: str) -> List[str]:
    if raw.lower() == "all":
        return list(CONDITIONS)
    requested = [
        part.strip().upper() for part in raw.split(",") if part.strip()
    ]
    for condition in requested:
        if condition not in CONDITIONS:
            raise ValueError(
                f"Unknown condition {condition!r}; expected A, B, C or all"
            )
    if not requested:
        raise ValueError("No conditions requested")
    return requested


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m evaluate.research_harness",
        description=(
            "Execute the research benchmark under Conditions A (single "
            "provider, raw answer), B (GPT+Gemini+Grok, raw answers) and C "
            "(full ClearCompare pipeline). Use --dry-run to validate the "
            "benchmark and print the execution plan without contacting any "
            "provider."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate the benchmark and print the plan; no provider calls",
    )
    parser.add_argument(
        "--condition",
        default="all",
        help="Condition(s) to run: A, B, C, comma-separated, or all "
        "(default: %(default)s)",
    )
    parser.add_argument(
        "--dataset",
        default=str(DEFAULT_DATASET),
        help="Benchmark JSONL (default: the frozen research benchmark)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Only the first N questions (smoke tests)",
    )
    parser.add_argument(
        "--provider",
        default=CONDITION_A_DEFAULT_PROVIDER,
        choices=sorted(_RAW_RUNNER_NAMES),
        help="Provider for Condition A (default: %(default)s)",
    )
    parser.add_argument(
        "--run-id",
        default=None,
        help="Run identifier (default: UTC timestamp)",
    )
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Directory for run artefacts (default: %(default)s)",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=1.0,
        help="Seconds between provider calls (default: %(default)s)",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        conditions = _normalise_conditions(args.condition)
    except ValueError as exc:
        parser.error(str(exc))

    from evaluate.research_scorer import (  # noqa: PLC0415
        benchmark_sha256,
        load_benchmark,
    )

    dataset_path = Path(args.dataset)
    try:
        benchmark_records = load_benchmark(dataset_path)
    except ValueError as exc:
        parser.error(str(exc))
    dataset_sha256 = benchmark_sha256(dataset_path)

    run_id = args.run_id or _new_run_id()
    output_dir = Path(args.output_dir)

    if args.dry_run:
        plan = build_plan(
            dataset_path=dataset_path,
            conditions=conditions,
            limit=args.limit,
            provider=args.provider,
            output_dir=output_dir,
            run_id=run_id,
            benchmark_records=benchmark_records,
            dataset_sha256=dataset_sha256,
        )
        print(json.dumps(plan, indent=2))
        if plan["frozen_benchmark_unchanged"] is False:
            print("ERROR: frozen benchmark checksum mismatch.", file=sys.stderr)
            return 1
        return 0

    scoped = list(benchmark_records)
    if args.limit is not None:
        scoped = scoped[:args.limit]

    started_utc = _utc_now()
    written: List[Path] = []
    for condition in conditions:
        if condition == "A":
            records = run_condition_a(
                scoped, run_id, provider=args.provider, sleep_s=args.sleep
            )
        elif condition == "B":
            records = run_condition_b(scoped, run_id, sleep_s=args.sleep)
        else:
            records = run_condition_c(scoped, run_id, sleep_s=args.sleep)
        written.append(
            write_run_file(
                output_dir=output_dir,
                run_id=run_id,
                condition=condition,
                records=records,
                dataset_path=dataset_path,
                started_utc=started_utc,
                dataset_sha256=dataset_sha256,
            )
        )

    for path in written:
        print(f"Wrote {path}")
    print(
        "Score with: python -m evaluate.research_scorer "
        + " ".join(
            f"--run {condition}={path}"
            for condition, path in zip(conditions, written)
        )
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())






