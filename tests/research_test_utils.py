"""Shared fixtures for the research harness tests.

Everything here is offline: no network, no LLM, no provider SDKs.  The
fixtures mirror the frozen benchmark's schema (claim-level ground truth with
``label`` / ``question_relevance`` / ``claim_structure``) at toy scale so the
scoring maths can be hand-verified.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

CATEGORIES = {
    "general": "general-knowledge",
    "disputed": "disputed",
    "abstention": "evidence-insufficient",
    "time": "time-sensitive",
}


def make_claim(
    claim_id: str,
    text: str,
    label: str,
    relevance: str = "core",
    structure: str = "atomic",
) -> Dict[str, Any]:
    return {
        "claim_id": claim_id,
        "text": text,
        "label": label,
        "question_relevance": relevance,
        "claim_structure": structure,
        "sources": ["https://example.org/source"],
    }


def make_record(
    question_id: str,
    claims: Sequence[Dict[str, Any]],
    category: str = CATEGORIES["general"],
    difficulty: str = "medium",
    valid_as_of: Optional[str] = None,
    question: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "id": question_id,
        "category": category,
        "difficulty": difficulty,
        "verdict_expectation": "MIXED",
        "question": question or f"Question for {question_id}?",
        "source": "tests",
        "ground_truth": {
            "reference_answer": "",
            "verdict_expectation": "MIXED",
            "valid_as_of": valid_as_of,
            "claims": list(claims),
        },
    }


def factual_benchmark() -> List[Dict[str, Any]]:
    """One ordinary question: TRUE, FALSE and an extra TRUE core claim."""
    return [
        make_record(
            "FQ-001",
            [
                make_claim("FQ-001-C1", "Alpha fact one.", "TRUE"),
                make_claim("FQ-001-C2", "Beta fact two.", "FALSE"),
                make_claim("FQ-001-C3", "Gamma fact three.", "TRUE"),
            ],
        )
    ]


def raw_record(
    run_id: str,
    condition: str,
    question_id: str,
    question: str,
    provider: str,
    raw_answer: Optional[str],
    status: str = "success",
    error: Optional[str] = None,
    latency_s: float = 0.1,
) -> Dict[str, Any]:
    return {
        "run_id": run_id,
        "condition": condition,
        "question_id": question_id,
        "question": question,
        "provider": provider,
        "raw_answer": raw_answer,
        "status": status,
        "latency_s": latency_s,
        "error": error,
        "timestamp_utc": "2026-09-27T00:00:00Z",
    }


def pipeline_model(
    model_key: str,
    claims: Sequence[Tuple[str, str]],
    status: str = "verified",
) -> Dict[str, Any]:
    """One model entry shaped like the orchestrator's output."""
    return {
        "model": model_key.upper(),
        "model_key": model_key,
        "status": status,
        "answer": "answer text",
        "verification_status": "COMPLETED",
        "overall": {},
        "overall_score": 1.0,
        "claims": [
            {
                "claim_id": f"claim_{index}",
                "claim": text,
                "verdict": verdict,
                "confidence": 0.9,
                "evidence": [
                    {
                        "url": "https://example.org/evidence",
                        "evidence_label": "SUPPORTS",
                    }
                ],
                "supporting_sources": [],
                "contradicting_sources": [],
                "retrieval_status": "SUCCESS",
                "retrieval_telemetry": {"providers_attempted": ["tavily"]},
                "queries": ["query"],
                "errors": [],
            }
            for index, (text, verdict) in enumerate(claims, start=1)
        ],
    }


def c_record(
    run_id: str,
    question_id: str,
    question: str,
    provider_claims: Dict[str, Sequence[Tuple[str, str]]],
    status: str = "success",
    error: Optional[str] = None,
) -> Dict[str, Any]:
    """Condition C run record with full pipeline artefacts preserved."""
    models = [
        pipeline_model(model_key, claims)
        for model_key, claims in provider_claims.items()
    ]
    pipeline_output = (
        {
            "question": question,
            "models": models,
            "ranking": [],
            "best_answer": "answer text",
            "best_model_key": next(iter(provider_claims), None),
            "telemetry": {"configured_models": len(models)},
        }
        if status == "success"
        else None
    )
    return {
        "run_id": run_id,
        "condition": "C",
        "question_id": question_id,
        "question": question,
        "provider": "clearcompare_pipeline",
        "raw_answer": "answer text" if status == "success" else None,
        "status": status,
        "latency_s": 0.5,
        "error": error,
        "timestamp_utc": "2026-09-27T00:00:00Z",
        "extracted_claims": [],
        "retrieval_summary": {},
        "pipeline_output": pipeline_output,
    }
