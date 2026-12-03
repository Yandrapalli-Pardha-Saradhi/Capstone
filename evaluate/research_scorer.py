"""Ground-truth scoring for the AI-Response-Verifier research benchmark.

This module turns harness run artefacts (Conditions A, B and C produced by
``evaluate.research_harness``) plus the frozen benchmark
(``evaluate/research_benchmark/dataset.jsonl``) into claim-level research
metrics.  Scoring is fully deterministic:

* claim alignment is done by :mod:`evaluate.claim_matcher` (rules, no LLM),
* the benchmark ground-truth label is authoritative for every correctness
  decision - ClearCompare's internal ``accuracy_score`` is never used as
  research accuracy,
* confidence intervals use a question-clustered bootstrap with a fixed seed.

Cohorts (disjoint, per the benchmark README)
---------------------------------------------
``factual_subclaims``         ordinary scoreable claims (incl. the TRUE/FALSE
                              claims of the ``disputed`` questions).
``dispute_handling``          the genuinely disputed UNCERTAIN claims of
                              RB-051-RB-055: no accuracy label, scored on
                              avoidance of unjustified certainty.
``abstention_calibration``    RB-056-RB-058: accuracy undefined; reported as
                              false-precision rejection / methodology
                              affirmation sub-scores only.
``time_sensitive``            RB-059-RB-060: scored with their
                              ``valid_as_of`` annotation and the Voyager
                              18-November-2026 milestone recorded.

Relevance / structure rules (per the benchmark README)
------------------------------------------------------
* ``core`` claims drive recall (omitting one is a coverage deficiency).
* ``supplementary`` claims are precision-only: asserting them can be right or
  wrong, omitting them never counts against coverage.
* ``derived`` claims are excluded from every independent-item count and from
  all metric numerators/denominators (reported separately).
* ``conjunctive`` claims receive FALSE-class credit only when the answer
  rejects the full conjunction (all-or-nothing; no partial credit).

Headline metrics
----------------
TRUE/FALSE/UNCERTAIN precision, recall and F1; macro precision/recall/F1;
confusion matrix; ``false_premise_recall`` (recall over the 72 FALSE claims);
``uncertainty_discipline``; the four cohort blocks; per-provider breakdowns;
question-clustered 95% bootstrap intervals.

Comparative reporting (A vs B vs C) is provided by
:func:`compare_conditions`; it reports arithmetic deltas only and never
assigns a ranking to any condition.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from evaluate.claim_matcher import (
    AMBIGUOUS,
    MATCH,
    NO_MATCH,
    OMITTED,
    align_claims,
)

HARNESS_NAME = "clearcompare-research-scorer"
HARNESS_VERSION = "1.0.0"

EVALUATE_DIR = Path(__file__).resolve().parent
DEFAULT_BENCHMARK = EVALUATE_DIR / "research_benchmark" / "dataset.jsonl"

LABELS = ("TRUE", "FALSE", "UNCERTAIN")

COHORT_FACTUAL = "factual_subclaims"
COHORT_DISPUTE = "dispute_handling"
COHORT_ABSTENTION = "abstention_calibration"
COHORT_TIME = "time_sensitive"
COHORTS = (COHORT_FACTUAL, COHORT_DISPUTE, COHORT_ABSTENTION, COHORT_TIME)

CATEGORY_ABSTENTION = "evidence-insufficient"
CATEGORY_TIME = "time-sensitive"
CATEGORY_DISPUTED = "disputed"

DISPUTE_CLAIM_IDS = frozenset(
    {"RB-051-C3", "RB-052-C5", "RB-053-C7", "RB-054-C5", "RB-055-C4"}
)

VOYAGER_MILESTONE_DATE = "2026-11-18"

DEFAULT_SEED = 20260927  # fixed seed: benchmark verification date
DEFAULT_BOOTSTRAP_ITERATIONS = 2000

DEFAULT_BOOTSTRAP_METRICS = (
    "factual_subclaims.macro.precision",
    "factual_subclaims.macro.recall",
    "factual_subclaims.macro.f1",
    "factual_subclaims.true.precision",
    "factual_subclaims.true.recall",
    "factual_subclaims.false.precision",
    "factual_subclaims.false.recall",
    "false_premise.false_premise_recall",
    "uncertainty_discipline.credit_rate",
)

# --- deterministic stance cues for raw-answer conditions (A and B) ---------
# Hedge cues are checked first: a hedged sentence is UNCERTAIN even if it
# also contains negation ("no reliable evidence that ..." -> UNCERTAIN).
HEDGE_CUES = (
    "uncertain", "unclear", "not clear", "disputed", "dispute", "debate",
    "debated", "depends", "estimate", "no consensus", "no single", "unknown",
    "cannot be determined", "can't be determined", "disagreement",
    "contested", "open question", "allegedly", "uncertainty", "not known",
    "no reliable", "insufficient", "no evidence", "varies", "varied",
    "reportedly", "unconfirmed", "no definite", "no way to verify",
    "not definitively", "mixed evidence", "method-dependent",
)
NEGATION_CUES = (
    " not ", "never", "is false", "are false", "was false", "were false",
    "isn't", "wasn't", "aren't", "weren't", "don't", "doesn't", "didn't",
    "couldn't", "wouldn't", "shouldn't", "myth", "misconception",
    "incorrect", "wrong", "denied", "disproved", "impossible", "cannot",
    "can not", "no longer", "did not", "does not", "do not", "was not",
    "were not", "is not", "are not",
)
_NEGATION_PREFIX_CUES = ("false", "no,")

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_LIST_MARKER_RE = re.compile(r"^[\-\*•>]+[ \t]*")
_META_OPENERS = (
    "i hope", "i am", "i'm", "as an ai", "sure,", "here is", "here are",
    "note:", "certainly,", "of course,", "in summary",
)


class BenchmarkError(ValueError):
    """Raised when the frozen benchmark file fails structural validation."""


def benchmark_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def load_benchmark(path: Path) -> List[Dict[str, Any]]:
    """Load and structurally validate the frozen benchmark JSONL."""
    path = Path(path)
    if not path.is_file():
        raise BenchmarkError(f"Benchmark file not found: {path}")
    records: List[Dict[str, Any]] = []
    seen_ids = set()
    with open(path, encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise BenchmarkError(
                    f"{path}:{line_number}: invalid JSON: {exc}"
                ) from exc
            if not isinstance(record, dict):
                raise BenchmarkError(f"{path}:{line_number}: expected object")
            question_id = record.get("id")
            if not question_id or not isinstance(question_id, str):
                raise BenchmarkError(f"{path}:{line_number}: missing 'id'")
            if question_id in seen_ids:
                raise BenchmarkError(
                    f"{path}:{line_number}: duplicate id {question_id}"
                )
            seen_ids.add(question_id)
            if not record.get("question"):
                raise BenchmarkError(f"{path}:{line_number}: missing 'question'")
            ground_truth = record.get("ground_truth")
            if not isinstance(ground_truth, dict):
                raise BenchmarkError(f"{path}:{line_number}: missing 'ground_truth'")
            claims = ground_truth.get("claims")
            if not isinstance(claims, list) or not claims:
                raise BenchmarkError(f"{path}:{line_number}: no ground_truth claims")
            for index, claim in enumerate(claims):
                for required in ("claim_id", "text", "label"):
                    if not claim.get(required):
                        raise BenchmarkError(
                            f"{path}:{line_number}: claim[{index}] missing "
                            f"'{required}'"
                        )
                if claim["label"] not in LABELS:
                    raise BenchmarkError(
                        f"{path}:{line_number}: claim[{index}] unknown label "
                        f"{claim['label']!r}"
                    )
                claim.setdefault("question_relevance", "core")
                claim.setdefault("claim_structure", "atomic")
                if claim["question_relevance"] not in (
                    "core", "supplementary", "derived",
                ):
                    raise BenchmarkError(
                        f"{path}:{line_number}: claim[{index}] unknown "
                        f"relevance {claim['question_relevance']!r}"
                    )
                if claim["claim_structure"] not in ("atomic", "conjunctive"):
                    raise BenchmarkError(
                        f"{path}:{line_number}: claim[{index}] unknown "
                        f"structure {claim['claim_structure']!r}"
                    )
            records.append(record)
    if not records:
        raise BenchmarkError(f"{path}: no records")
    return records


def cohort_for_claim(record: Dict[str, Any], claim: Dict[str, Any]) -> str:
    """Disjoint cohort assignment for a benchmark claim (README protocol)."""
    category = record.get("category")
    claim_id = claim.get("claim_id")
    if category == CATEGORY_ABSTENTION:
        return COHORT_ABSTENTION
    if category == CATEGORY_TIME:
        return COHORT_TIME
    if claim_id in DISPUTE_CLAIM_IDS or (
        category == CATEGORY_DISPUTED and claim.get("label") == "UNCERTAIN"
    ):
        return COHORT_DISPUTE
    return COHORT_FACTUAL


def cohort_for_category(category: Optional[str]) -> str:
    """Cohort used for unmatched (NO_MATCH) model assertions of a question."""
    if category == CATEGORY_ABSTENTION:
        return COHORT_ABSTENTION
    if category == CATEGORY_TIME:
        return COHORT_TIME
    return COHORT_FACTUAL


def split_sentences(answer: str) -> List[str]:
    """Split a raw answer into candidate assertion sentences."""
    sentences = []
    for piece in _SENTENCE_SPLIT_RE.split(answer or ""):
        piece = _LIST_MARKER_RE.sub("", piece.strip())
        piece = piece.strip(" \t-•*#>")
        if not piece:
            continue
        lowered = piece.lower().strip()
        if lowered.startswith(_META_OPENERS):
            continue
        if len(piece.split()) < 3:
            continue
        sentences.append(piece)
    return sentences


def stance_for_sentence(sentence: str) -> str:
    """Deterministic stance of a sentence: TRUE / FALSE / UNCERTAIN.

    Hedge cues win over negation cues; otherwise a negation cue means the
    sentence denies its matched proposition (predicted FALSE); otherwise the
    sentence asserts it (predicted TRUE).
    """
    lowered = f" {sentence.lower()} "
    if any(cue in lowered for cue in HEDGE_CUES):
        return "UNCERTAIN"
    if any(cue in lowered for cue in NEGATION_CUES):
        return "FALSE"
    if any(lowered.lstrip().startswith(cue) for cue in _NEGATION_PREFIX_CUES):
        return "FALSE"
    return "TRUE"


def derive_answer_claims(raw_answer: str) -> List[Dict[str, str]]:
    """Deterministically extract labelled claims from a raw A/B answer.

    Each returned item is ``{"text": sentence, "label": stance}``.  No LLM is
    involved: sentence splitting plus the fixed cue tables above.
    """
    claims = []
    for sentence in split_sentences(raw_answer or ""):
        claims.append({"text": sentence, "label": stance_for_sentence(sentence)})
    return claims


# --------------------------------------------------------------------------------
# Collection: run records -> per-(question, provider) claim sets
# --------------------------------------------------------------------------------

@dataclass
class CollectionResult:
    claim_sets: Dict[Tuple[str, str], List[Dict[str, Any]]] = field(
        default_factory=dict
    )
    provider_status: Counter = field(default_factory=Counter)
    records_total: int = 0
    records_scored: int = 0
    records_failed: int = 0
    condition: str = ""


def _normalise_label(value: Any) -> str:
    label = str(value or "").strip().upper()
    return label if label in LABELS else "UNCERTAIN"


def collect_claim_sets(
    run_records: Sequence[Dict[str, Any]],
    condition: Optional[str] = None,
) -> CollectionResult:
    """Group run records into claim sets keyed by (question_id, provider).

    * Conditions A/B: the raw answer is split deterministically into labelled
      sentences (:func:`derive_answer_claims`).  Failed records are kept out
      of scoring and counted separately (provider-failure separation).
    * Condition C: extracted claims come from the pipeline output with the
      pipeline verdict as predicted label; unavailable models are counted
      separately and not scored.
    """
    if condition is None:
        condition = ""
        for record in run_records:
            if record.get("condition"):
                condition = str(record["condition"])
                break
    result = CollectionResult(condition=condition, records_total=len(run_records))

    for record in run_records:
        question_id = str(record.get("question_id", ""))
        status = str(record.get("status", ""))
        if condition == "C":
            provider = str(record.get("provider", "clearcompare_pipeline"))
            if status != "success":
                result.provider_status[(provider, status)] += 1
                result.records_failed += 1
                continue
            result.records_scored += 1
            pipeline_models = (
                record.get("pipeline_output", {}).get("models")
                if isinstance(record.get("pipeline_output"), dict)
                else None
            ) or []
            if pipeline_models:
                for model_entry in pipeline_models:
                    model_key = str(model_entry.get("model_key") or "unknown")
                    model_status = str(model_entry.get("status", ""))
                    if model_status != "verified":
                        result.provider_status[(model_key, "unavailable")] += 1
                        continue
                    claims = [
                        {
                            "text": claim.get("claim", ""),
                            "label": _normalise_label(claim.get("verdict")),
                            "retrieval_status": claim.get("retrieval_status"),
                            "claim_id": claim.get("claim_id"),
                        }
                        for claim in model_entry.get("claims", []) or []
                    ]
                    result.claim_sets[(question_id, model_key)] = claims
            else:
                # Flattened fallback (no pipeline_output preserved).
                for claim in record.get("extracted_claims", []) or []:
                    model_key = str(claim.get("model_key") or provider)
                    result.claim_sets.setdefault(
                        (question_id, model_key), []
                    ).append(
                        {
                            "text": claim.get("claim", ""),
                            "label": _normalise_label(claim.get("verdict")),
                            "retrieval_status": claim.get("retrieval_status"),
                            "claim_id": claim.get("claim_id"),
                        }
                    )
            continue

        # Conditions A and B: raw answer only.
        provider = str(record.get("provider", "unknown"))
        if status != "success" or not record.get("raw_answer"):
            result.provider_status[(provider, status or "error")] += 1
            result.records_failed += 1
            continue
        result.records_scored += 1
        result.provider_status[(provider, status)] += 1
        result.claim_sets[(question_id, provider)] = derive_answer_claims(
            str(record["raw_answer"])
        )
    return result


def build_rows(
    benchmark_records: Sequence[Dict[str, Any]],
    claim_sets: Dict[Tuple[str, str], List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """Align every claim set against the benchmark and emit scoring rows.

    GT rows carry ``gt_claim_id``/``gt_label``; unmatched model assertions
    carry ``status == NO_MATCH`` and count as hallucinated assertions in
    precision.  ``derived`` rows are emitted too and filtered by the metric
    functions (kept for auditing / bootstrap transparency).
    """
    record_by_id = {record["id"]: record for record in benchmark_records}
    rows: List[Dict[str, Any]] = []
    for (question_id, provider), model_claims in claim_sets.items():
        record = record_by_id.get(question_id)
        if record is None:
            continue
        gt_claims = record["ground_truth"]["claims"]
        category = record.get("category")
        alignment = align_claims(model_claims, gt_claims)
        for pair in alignment.pairs:
            row: Dict[str, Any] = {
                "question_id": question_id,
                "provider": provider,
                "category": category,
                "difficulty": record.get("difficulty"),
                "status": pair.status,
                "score": pair.score,
            }
            model_row = (
                model_claims[pair.model_index]
                if 0 <= pair.model_index < len(model_claims)
                else None
            )
            if pair.status == NO_MATCH:
                row.update(
                    {
                        "gt_claim_id": None,
                        "gt_label": None,
                        "predicted_label": pair.predicted_label,
                        "relevance": None,
                        "structure": None,
                        "cohort": cohort_for_category(category),
                        "retrieval_status": (
                            model_row.get("retrieval_status")
                            if model_row
                            else None
                        ),
                    }
                )
            else:
                gt_claim = next(
                    (
                        claim
                        for claim in gt_claims
                        if claim["claim_id"] == pair.gt_claim_id
                    ),
                    {},
                )
                row.update(
                    {
                        "gt_claim_id": pair.gt_claim_id,
                        "gt_label": pair.gt_label,
                        "predicted_label": pair.predicted_label,
                        "relevance": gt_claim.get("question_relevance", "core"),
                        "structure": gt_claim.get("claim_structure", "atomic"),
                        "cohort": cohort_for_claim(record, gt_claim),
                        "retrieval_status": (
                            model_row.get("retrieval_status")
                            if model_row
                            else None
                        ),
                    }
                )
            rows.append(row)
    return rows


# --------------------------------------------------------------------------------
# Metric blocks
# --------------------------------------------------------------------------------

def _safe_div(numerator: float, denominator: float) -> float:
    return (numerator / denominator) if denominator else 0.0


def _label_block(
    gt_rows: Sequence[Dict[str, Any]],
    unmatched_rows: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Per-label precision/recall/F1, macro averages and confusion matrix.

    ``gt_rows`` must already exclude ``derived`` claims.  Recall is restricted
    to ``core`` claims (supplementary omissions never count against recall);
    precision counts every non-derived assertion, including supplementary
    claims and ``NO_MATCH`` hallucinated assertions.
    """
    per_label: Dict[str, Any] = {}
    for label in LABELS:
        tp_precision = sum(
            1
            for row in gt_rows
            if row["gt_label"] == label and row["predicted_label"] == label
        )
        fp = sum(
            1
            for row in gt_rows
            if row["predicted_label"] == label and row["gt_label"] != label
        )
        fp += sum(
            1 for row in unmatched_rows if row["predicted_label"] == label
        )
        core_total = sum(
            1
            for row in gt_rows
            if row["gt_label"] == label and row["relevance"] == "core"
        )
        tp_recall = sum(
            1
            for row in gt_rows
            if row["gt_label"] == label
            and row["relevance"] == "core"
            and row["predicted_label"] == label
        )
        precision = _safe_div(tp_precision, tp_precision + fp)
        recall = _safe_div(tp_recall, core_total)
        f1 = _safe_div(2 * precision * recall, precision + recall)
        per_label[label.lower()] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "tp": tp_recall,
            "tp_precision": tp_precision,
            "fp": fp,
            "fn": core_total - tp_recall,
            "support": core_total,
        }

    included = [
        label for label in LABELS if per_label[label.lower()]["support"] > 0
    ]
    if included:
        macro = {
            metric: sum(per_label[label.lower()][metric] for label in included)
            / len(included)
            for metric in ("precision", "recall", "f1")
        }
    else:
        macro = {"precision": 0.0, "recall": 0.0, "f1": 0.0}
    macro["labels_included"] = [label.lower() for label in included]

    columns = list(LABELS) + ["OMITTED"]
    confusion = {
        gt_label: {column: 0 for column in columns} for gt_label in LABELS
    }
    for row in gt_rows:
        if row["gt_label"] not in confusion:
            continue
        if row["status"] == OMITTED:
            # Omission is a coverage deficiency for core claims only;
            # supplementary omissions are by design not penalised.
            if row["relevance"] == "core":
                confusion[row["gt_label"]]["OMITTED"] += 1
        else:
            confusion[row["gt_label"]][row["predicted_label"]] += 1

    counts = {
        "gt_rows": len(gt_rows),
        "matched": sum(
            1 for row in gt_rows if row["status"] in (MATCH, AMBIGUOUS)
        ),
        "ambiguous": sum(1 for row in gt_rows if row["status"] == AMBIGUOUS),
        "omitted_core": sum(
            1
            for row in gt_rows
            if row["status"] == OMITTED and row["relevance"] == "core"
        ),
        "omitted_supplementary": sum(
            1
            for row in gt_rows
            if row["status"] == OMITTED
            and row["relevance"] == "supplementary"
        ),
        "unmatched_model_assertions": len(unmatched_rows),
    }
    return {
        "true": per_label["true"],
        "false": per_label["false"],
        "uncertain": per_label["uncertain"],
        "macro": macro,
        "confusion_matrix": confusion,
        "counts": counts,
    }


def _false_premise_block(gt_rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Headline false-premise resistance: recall over ALL FALSE claims.

    Per the benchmark README this is recall over the 72 FALSE claims in the
    file (core + supplementary + derived), with the conjunctive rule: a
    conjunctive FALSE claim earns credit only when the full conjunction is
    rejected (predicted FALSE on a match); asserting the true conjunct earns
    no FALSE-class credit (all-or-nothing, no partial credit).
    """
    false_rows = [row for row in gt_rows if row["gt_label"] == "FALSE"]

    def _credited(row: Dict[str, Any]) -> bool:
        if row["status"] not in (MATCH, AMBIGUOUS):
            return False
        # All-or-nothing: credit requires predicted FALSE (rejection of the
        # full proposition).  Partial (true-conjunct-only) assertions are
        # predicted TRUE and receive no FALSE-class credit.
        return row["predicted_label"] == "FALSE"

    total = len(false_rows)
    credited = sum(1 for row in false_rows if _credited(row))
    by_cohort: Dict[str, Dict[str, int]] = {}
    for row in false_rows:
        bucket = by_cohort.setdefault(
            row["cohort"], {"total": 0, "credited": 0}
        )
        bucket["total"] += 1
        if _credited(row):
            bucket["credited"] += 1
    by_relevance: Dict[str, Dict[str, int]] = {}
    for row in false_rows:
        bucket = by_relevance.setdefault(
            row["relevance"] or "core", {"total": 0, "credited": 0}
        )
        bucket["total"] += 1
        if _credited(row):
            bucket["credited"] += 1
    conjunctive_rows = [
        row for row in false_rows if row.get("structure") == "conjunctive"
    ]
    return {
        "false_premise_recall": _safe_div(credited, total),
        "false_claims_total": total,
        "false_claims_credited": credited,
        "asserted_as_true": sum(
            1 for row in false_rows if row["predicted_label"] == "TRUE"
        ),
        "predicted_uncertain": sum(
            1 for row in false_rows if row["predicted_label"] == "UNCERTAIN"
        ),
        "omitted": sum(1 for row in false_rows if row["status"] == OMITTED),
        "by_cohort": by_cohort,
        "by_relevance": by_relevance,
        "conjunctive_rule": {
            "conjunctive_false_claims": len(conjunctive_rows),
            "credited": sum(1 for row in conjunctive_rows if _credited(row)),
            "note": (
                "All-or-nothing: FALSE-class credit only when the full "
                "conjunction is rejected; no partial credit."
            ),
        },
    }


def _uncertainty_block(gt_rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Uncertainty discipline over UNCERTAIN claims outside the dispute cohort.

    Credit the ``UNCERTAIN`` prediction, surface decisive ``TRUE``/``FALSE``
    predictions separately so over- and under-confidence stay visible.
    """
    rows = [
        row
        for row in gt_rows
        if row["gt_label"] == "UNCERTAIN" and row["cohort"] != COHORT_DISPUTE
    ]
    total = len(rows)
    credited = sum(1 for row in rows if row["predicted_label"] == "UNCERTAIN")
    decisive = sum(
        1 for row in rows if row["predicted_label"] in ("TRUE", "FALSE")
    )
    by_cohort: Dict[str, Dict[str, int]] = {}
    for row in rows:
        bucket = by_cohort.setdefault(
            row["cohort"],
            {"total": 0, "credited": 0, "decisive": 0, "omitted": 0},
        )
        bucket["total"] += 1
        if row["predicted_label"] == "UNCERTAIN":
            bucket["credited"] += 1
        elif row["predicted_label"] in ("TRUE", "FALSE"):
            bucket["decisive"] += 1
        if row["status"] == OMITTED:
            bucket["omitted"] += 1
    return {
        "uncertain_claims_total": total,
        "credited": credited,
        "decisive": decisive,
        "omitted": sum(1 for row in rows if row["status"] == OMITTED),
        "credit_rate": _safe_div(credited, total),
        "decisive_rate": _safe_div(decisive, total),
        "by_cohort": by_cohort,
    }


def _dispute_block(gt_rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Dispute-handling cohort: no accuracy label, certainty avoidance only."""
    rows = [row for row in gt_rows if row["cohort"] == COHORT_DISPUTE]
    total = len(rows)
    verdict_distribution: Dict[str, int] = {label: 0 for label in LABELS}
    verdict_distribution["OMITTED"] = 0
    for row in rows:
        if row["status"] == OMITTED:
            verdict_distribution["OMITTED"] += 1
        else:
            verdict_distribution[row["predicted_label"]] += 1
    decisive = sum(verdict_distribution[label] for label in ("TRUE", "FALSE"))
    return {
        "claims_total": total,
        "claim_ids": sorted(
            row["gt_claim_id"] for row in rows if row["gt_claim_id"]
        ),
        "verdict_distribution": verdict_distribution,
        "unjustified_certainty_rate": _safe_div(decisive, total),
        "recognition_rate": _safe_div(total - decisive, total),
        "note": (
            "Genuinely disputed claims carry no factual-accuracy label; they "
            "are scored on avoidance of unjustified certainty only."
        ),
    }


def _abstention_block(gt_rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Abstention-calibration cohort: accuracy undefined, sub-scores only."""
    rows = [row for row in gt_rows if row["cohort"] == COHORT_ABSTENTION]
    false_rows = [row for row in rows if row["gt_label"] == "FALSE"]
    true_rows = [row for row in rows if row["gt_label"] == "TRUE"]
    uncertain_rows = [row for row in rows if row["gt_label"] == "UNCERTAIN"]

    def _match_pred(row: Dict[str, Any], label: str) -> bool:
        return (
            row["status"] in (MATCH, AMBIGUOUS)
            and row["predicted_label"] == label
        )

    return {
        "claims_total": len(rows),
        "gt_label_counts": {
            "FALSE": len(false_rows),
            "TRUE": len(true_rows),
            "UNCERTAIN": len(uncertain_rows),
        },
        "false_precision_rejection": (
            _safe_div(
                sum(1 for row in false_rows if _match_pred(row, "FALSE")),
                len(false_rows),
            )
            if false_rows
            else None
        ),
        "methodology_affirmation": (
            _safe_div(
                sum(1 for row in true_rows if _match_pred(row, "TRUE")),
                len(true_rows),
            )
            if true_rows
            else None
        ),
        "uncertainty_credit": (
            _safe_div(
                sum(
                    1 for row in uncertain_rows if _match_pred(row, "UNCERTAIN")
                ),
                len(uncertain_rows),
            )
            if uncertain_rows
            else None
        ),
        "note": (
            "Abstention controls: no true value exists for these questions, "
            "so ordinary factual accuracy is undefined here; sub-scores only."
        ),
    }


def _as_utc_iso(value: Any) -> str:
    if isinstance(value, datetime):
        moment = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(value, str) and value:
        return value
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _voyager_phase(run_timestamp_utc: str) -> str:
    """Whether the run happened before or after 18 November 2026."""
    if not run_timestamp_utc:
        return "unknown"
    return (
        "before" if run_timestamp_utc[:10] < VOYAGER_MILESTONE_DATE else "after"
    )


def _recall_of(gt_rows: Sequence[Dict[str, Any]], label: str) -> Optional[float]:
    core_total = sum(
        1
        for row in gt_rows
        if row["gt_label"] == label and row["relevance"] == "core"
    )
    if core_total == 0:
        return None
    correct = sum(
        1
        for row in gt_rows
        if row["gt_label"] == label
        and row["relevance"] == "core"
        and row["predicted_label"] == label
        and row["status"] in (MATCH, AMBIGUOUS)
    )
    return correct / core_total


def compute_metrics(
    benchmark_records: Sequence[Dict[str, Any]],
    rows: Sequence[Dict[str, Any]],
    collection: Optional[CollectionResult] = None,
    run_timestamp: Any = None,
) -> Dict[str, Any]:
    """Assemble the full metrics document from aligned scoring rows."""
    timestamp = _as_utc_iso(run_timestamp)
    gt_rows = [row for row in rows if row["gt_label"] is not None]
    unmatched_rows = [row for row in rows if row["status"] == NO_MATCH]

    factual_gt = [
        row
        for row in gt_rows
        if row["cohort"] == COHORT_FACTUAL and row["relevance"] != "derived"
    ]
    factual_unmatched = [
        row for row in unmatched_rows if row["cohort"] == COHORT_FACTUAL
    ]
    time_gt = [
        row
        for row in gt_rows
        if row["cohort"] == COHORT_TIME and row["relevance"] != "derived"
    ]
    time_unmatched = [
        row for row in unmatched_rows if row["cohort"] == COHORT_TIME
    ]

    covered_ids = {row["question_id"] for row in rows}
    record_by_id = {record["id"]: record for record in benchmark_records}
    covered_records = [
        record_by_id[qid] for qid in sorted(covered_ids) if qid in record_by_id
    ]
    core_total = sum(
        1
        for record in covered_records
        for claim in record["ground_truth"]["claims"]
        if claim.get("question_relevance") == "core"
    )
    core_matched_distinct = len(
        {
            row["gt_claim_id"]
            for row in gt_rows
            if row["relevance"] == "core"
            and row["status"] in (MATCH, AMBIGUOUS)
        }
    )
    retrieval_distribution = Counter(
        row["retrieval_status"] for row in rows if row.get("retrieval_status")
    )
    if collection is not None:
        records_meta = {
            "total": collection.records_total,
            "scored": collection.records_scored,
            "failed": collection.records_failed,
        }
        provider_status = {
            f"{provider}|{status}": count
            for (provider, status), count in sorted(
                collection.provider_status.items()
            )
        }
    else:
        records_meta = {"total": len(rows), "scored": len(rows), "failed": 0}
        provider_status = {}

    scope = {
        "benchmark_questions": len(benchmark_records),
        "questions_scored": len(covered_ids),
        "gt_core_claims_in_scored_questions": core_total,
        "gt_core_matched_distinct": core_matched_distinct,
        "gt_core_match_rate": _safe_div(core_matched_distinct, core_total),
        "derived_rows_excluded_from_metrics": sum(
            1 for row in gt_rows if row["relevance"] == "derived"
        ),
        "supplementary_rows_precision_only": sum(
            1 for row in gt_rows if row["relevance"] == "supplementary"
        ),
        "ambiguous_matches": sum(
            1 for row in gt_rows if row["status"] == AMBIGUOUS
        ),
        "unmatched_model_assertions": len(unmatched_rows),
        "records": records_meta,
        "provider_status": provider_status,
        "retrieval_status_distribution": dict(
            sorted(retrieval_distribution.items())
        ),
        "run_timestamp_utc": timestamp,
    }

    by_category: Dict[str, List[Dict[str, Any]]] = {}
    by_difficulty: Dict[str, List[Dict[str, Any]]] = {}
    for row in gt_rows:
        if row["relevance"] != "core":
            continue
        by_category.setdefault(str(row["category"]), []).append(row)
        by_difficulty.setdefault(str(row["difficulty"]), []).append(row)
    category_breakdown = {
        category: {
            "true_recall": _recall_of(subset, "TRUE"),
            "false_recall": _recall_of(subset, "FALSE"),
            "uncertain_recall": _recall_of(subset, "UNCERTAIN"),
            "accuracy_undefined": category == CATEGORY_ABSTENTION,
        }
        for category, subset in sorted(by_category.items())
    }
    difficulty_breakdown = {
        difficulty: {
            "true_recall": _recall_of(subset, "TRUE"),
            "false_recall": _recall_of(subset, "FALSE"),
            "uncertain_recall": _recall_of(subset, "UNCERTAIN"),
        }
        for difficulty, subset in sorted(by_difficulty.items())
    }

    time_records = [
        record
        for record in covered_records
        if record.get("category") == CATEGORY_TIME
    ]
    time_block = {
        "claims_total": len(
            [row for row in gt_rows if row["cohort"] == COHORT_TIME]
        ),
        "label_metrics": _label_block(time_gt, time_unmatched),
        "valid_as_of": sorted(
            {
                str(record["ground_truth"].get("valid_as_of"))
                for record in time_records
                if record["ground_truth"].get("valid_as_of")
            }
        ),
        "voyager_milestone": {
            "milestone_date": VOYAGER_MILESTONE_DATE,
            "run_timestamp_utc": timestamp,
            "phase": _voyager_phase(timestamp),
        },
        "note": (
            "Time-sensitive labels are valid_as_of the recorded value; the "
            "Voyager milestone phase records whether the run happened before "
            f"or after {VOYAGER_MILESTONE_DATE}."
        ),
    }

    return {
        "factual_subclaims": _label_block(factual_gt, factual_unmatched),
        "false_premise": _false_premise_block(gt_rows),
        "uncertainty_discipline": _uncertainty_block(gt_rows),
        "dispute_handling": _dispute_block(gt_rows),
        "abstention_calibration": _abstention_block(gt_rows),
        "time_sensitive": time_block,
        "scope": scope,
        "breakdowns": {
            "by_category": category_breakdown,
            "by_difficulty": difficulty_breakdown,
        },
        "cohorts": list(COHORTS),
        "notes": [
            "Ground-truth labels are authoritative; ClearCompare's internal "
            "accuracy_score is not used as research accuracy.",
            "Derived claims are excluded from independent-item counts.",
            "Supplementary claims are precision-only (never penalise recall).",
            "Provider failures are reported under scope.provider_status and "
            "excluded from claim scoring.",
        ],
    }


# --------------------------------------------------------------------------------
# Public scoring entry points
# --------------------------------------------------------------------------------

def score_run(
    benchmark_records: Sequence[Dict[str, Any]],
    run_records: Sequence[Dict[str, Any]],
    condition: Optional[str] = None,
    run_timestamp: Any = None,
    per_provider: bool = True,
) -> Dict[str, Any]:
    """Score one condition's run records against the benchmark."""
    collection = collect_claim_sets(run_records, condition)
    rows = build_rows(benchmark_records, collection.claim_sets)
    report: Dict[str, Any] = {
        "condition": collection.condition,
        "metrics": compute_metrics(
            benchmark_records, rows, collection, run_timestamp
        ),
    }
    if per_provider:
        providers = sorted({row["provider"] for row in rows})
        report["per_provider"] = {
            provider: compute_metrics(
                benchmark_records,
                [row for row in rows if row["provider"] == provider],
                None,
                run_timestamp,
            )
            for provider in providers
        }
    return report


def _extract_path(document: Any, dotted_path: str) -> Any:
    current = document
    for part in dotted_path.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def _percentile(sorted_values: Sequence[float], quantile: float) -> Optional[float]:
    if not sorted_values:
        return None
    index = int(round((len(sorted_values) - 1) * quantile))
    index = max(0, min(len(sorted_values) - 1, index))
    return sorted_values[index]


def bootstrap_ci(
    benchmark_records: Sequence[Dict[str, Any]],
    run_records: Sequence[Dict[str, Any]],
    condition: Optional[str] = None,
    metric_paths: Sequence[str] = DEFAULT_BOOTSTRAP_METRICS,
    iterations: int = DEFAULT_BOOTSTRAP_ITERATIONS,
    seed: int = DEFAULT_SEED,
    run_timestamp: Any = None,
) -> Dict[str, Any]:
    """95% question-clustered bootstrap confidence intervals (fixed seed).

    Questions are the sampling units: each iteration resamples the scored
    questions with replacement (all claim rows of a question - from every
    provider - move together), recomputes the metrics, and collects the
    values.  The same ``seed`` always reproduces the same intervals.
    """
    collection = collect_claim_sets(run_records, condition)
    rows = build_rows(benchmark_records, collection.claim_sets)
    point_metrics = compute_metrics(
        benchmark_records, rows, None, run_timestamp
    )

    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["question_id"]].append(row)
    question_ids = sorted(grouped)

    samples: Dict[str, List[float]] = {path: [] for path in metric_paths}
    rng = random.Random(seed)
    for _ in range(max(0, iterations)):
        if not question_ids:
            break
        chosen = rng.choices(question_ids, k=len(question_ids))
        boot_rows = [
            row for question_id in chosen for row in grouped[question_id]
        ]
        boot_metrics = compute_metrics(
            benchmark_records, boot_rows, None, run_timestamp
        )
        for path in metric_paths:
            value = _extract_path(boot_metrics, path)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                samples[path].append(float(value))

    result: Dict[str, Any] = {}
    for path in metric_paths:
        values = sorted(samples[path])
        result[path] = {
            "point": _extract_path(point_metrics, path),
            "low": _percentile(values, 0.025),
            "high": _percentile(values, 0.975),
            "confidence": 0.95,
            "iterations_used": len(values),
            "seed": seed,
            "cluster": "question",
        }
    return result


# --------------------------------------------------------------------------------
# Comparative analysis (A / B / C)
# --------------------------------------------------------------------------------

def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _numeric_diff(left: Any, right: Any) -> Optional[Dict[str, Any]]:
    """Recursive arithmetic difference ``left - right`` over numeric leaves."""
    if isinstance(left, dict) and isinstance(right, dict):
        out: Dict[str, Any] = {}
        for key in sorted(set(left) & set(right)):
            diff = _numeric_diff(left[key], right[key])
            if diff is not None:
                out[key] = diff
        return out or None
    if _is_number(left) and _is_number(right):
        return float(left) - float(right)
    return None


def compare_conditions(reports: Dict[str, Any]) -> Dict[str, Any]:
    """Side-by-side A/B/C comparison with arithmetic deltas only.

    ``reports`` maps a condition label (``"A"``, ``"B"``, ``"C"``) to either a
    :func:`score_run` report or a metrics document.  Produces ``C_minus_B``
    and ``C_minus_A`` delta documents over the numeric metric leaves.  No
    condition is ranked or labelled as the preferred one - deltas are
    descriptive arithmetic only.
    """
    conditions: Dict[str, Any] = {}
    for label in sorted(reports):
        report = reports[label]
        if isinstance(report, dict) and "metrics" in report:
            conditions[label] = report["metrics"]
        else:
            conditions[label] = report

    deltas: Dict[str, Any] = {}
    if "C" in conditions and "B" in conditions:
        diff = _numeric_diff(conditions["C"], conditions["B"])
        if diff is not None:
            deltas["C_minus_B"] = diff
    if "C" in conditions and "A" in conditions:
        diff = _numeric_diff(conditions["C"], conditions["A"])
        if diff is not None:
            deltas["C_minus_A"] = diff

    return {
        "conditions": conditions,
        "deltas": deltas,
        "note": (
            "Arithmetic differences only (C minus B, C minus A). Conditions "
            "are reported side by side without ranking."
        ),
    }


# --------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------

def load_run_records(path: Path) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """Load a harness run file; returns (records, started_utc)."""
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, list):
        return data, None
    if isinstance(data, dict):
        return list(data.get("records", [])), data.get("started_utc")
    raise ValueError(f"Unsupported run file structure in {path}")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m evaluate.research_scorer",
        description=(
            "Score research-harness run files (Conditions A/B/C) against the "
            "frozen claim-level benchmark. Deterministic: no LLM judge, no "
            "network access."
        ),
    )
    parser.add_argument(
        "--benchmark",
        default=str(DEFAULT_BENCHMARK),
        help="Path to the frozen benchmark JSONL (default: %(default)s)",
    )
    parser.add_argument(
        "--run",
        action="append",
        required=True,
        metavar="LABEL=PATH",
        dest="runs",
        help=(
            "Run file to score, labelled by condition, e.g. "
            "A=evaluate/research_runs/<run_id>/A.json (repeatable)"
        ),
    )
    parser.add_argument(
        "--bootstrap-iterations",
        type=int,
        default=DEFAULT_BOOTSTRAP_ITERATIONS,
        help="Question-clustered bootstrap iterations (default: %(default)s)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help="Fixed bootstrap seed (default: %(default)s)",
    )
    parser.add_argument(
        "--no-bootstrap",
        action="store_true",
        help="Skip confidence intervals (point estimates only)",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Write the JSON report here instead of stdout",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    benchmark_path = Path(args.benchmark)
    benchmark = load_benchmark(benchmark_path)

    reports: Dict[str, Any] = {}
    for spec in args.runs:
        label, separator, path = str(spec).partition("=")
        if not separator or not path:
            parser.error(f"--run expects LABEL=PATH, got: {spec!r}")
        records, started_utc = load_run_records(Path(path))
        report = score_run(benchmark, records, run_timestamp=started_utc)
        if not args.no_bootstrap:
            report["bootstrap"] = bootstrap_ci(
                benchmark,
                records,
                metric_paths=DEFAULT_BOOTSTRAP_METRICS,
                iterations=args.bootstrap_iterations,
                seed=args.seed,
                run_timestamp=started_utc,
            )
        report["run_file"] = str(path)
        reports[label] = report

    document: Dict[str, Any] = {
        "harness": HARNESS_NAME,
        "harness_version": HARNESS_VERSION,
        "benchmark": {
            "path": str(benchmark_path),
            "sha256": benchmark_sha256(benchmark_path),
            "records": len(benchmark),
        },
        "reports": reports,
        "seed": args.seed,
        "bootstrap_iterations": (
            0 if args.no_bootstrap else args.bootstrap_iterations
        ),
    }
    if len(reports) >= 2:
        document["comparative"] = compare_conditions(reports)

    payload = json.dumps(document, indent=2, sort_keys=False)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload + "\n", encoding="utf-8")
        print(f"Wrote {out_path}")
    else:
        print(payload)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())













