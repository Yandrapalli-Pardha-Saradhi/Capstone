"""Orchestrate one question across configured models and existing verification."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional


ModelRunner = Callable[[str], str]


@dataclass(frozen=True)
class ModelDefinition:
    key: str
    name: str
    generate: ModelRunner


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _provider_error_category(error: Exception) -> str:
    """Expose a safe failure category while retaining detailed server logs."""
    message = str(error).lower()
    code = getattr(error, "code", None)
    status = getattr(error, "status", None)
    try:
        code_int = int(code)
    except (TypeError, ValueError):
        code_int = None
    if "credit_balance_exhausted" in message or "insufficient_quota" in message:
        return "INSUFFICIENT_CREDITS"
    if "credits or licenses" in message or "permission-denied" in message:
        return "INSUFFICIENT_CREDITS_OR_LICENSE"
    # HTTP 429 / explicit rate-limit wording (e.g. the OpenRouter free-tier
    # "free-models-per-day" cap or Groq "rate_limit_exceeded"). Checked after
    # the credit checks above so exhausted-quota messages keep their
    # category, and before auth/model/connection so the throttling itself
    # is reported instead of falling through to the generic categories.
    if (
        code_int == 429
        or "rate limit" in message
        or "rate-limit" in message
        or "ratelimit" in message
        or "too many requests" in message
    ):
        return "PROVIDER_RATE_LIMITED"
    if "authentication" in message or "invalid api key" in message or "unauthorized" in message:
        return "AUTHENTICATION_FAILED"
    if "model" in message and ("not found" in message or "does not exist" in message):
        return "MODEL_UNAVAILABLE"
    if "connection" in message or "timeout" in message:
        return "CONNECTION_FAILED"
    # Transient provider overload (e.g. Gemini 503 UNAVAILABLE / high demand).
    # Checked after auth/quota/model errors so those keep their existing,
    # more specific categories.
    if code_int == 503 or (isinstance(status, str) and status.upper() == "UNAVAILABLE"):
        return "PROVIDER_TEMPORARILY_UNAVAILABLE"
    if "503" in message and ("unavailable" in message or "high demand" in message):
        return "PROVIDER_TEMPORARILY_UNAVAILABLE"
    return "PROVIDER_REQUEST_FAILED"


def score_verified_answer(verification: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministically score a verified answer without another LLM.

    Directly supported claims contribute fully, uncertain claims contribute a
    small partial amount, and false claims receive a substantial penalty. The
    result also includes coverage and confidence so a long answer cannot win
    merely by containing more claims.

    When no claim could be extracted nothing was actually measured, so the
    result carries ``scorable: False``. The numeric fields stay numeric (the
    ranking layer sorts on them), but they are placeholders and consumers must
    not read ``0.0`` as "the worst possible answer".
    """
    claims = list(verification.get("claims") or [])
    total = len(claims)
    if not total:
        return {
            "accuracy_score": 0.0, "evidence_score": 0.0,
            "confidence_score": 0.0, "overall_score": 0.0,
            "total_claims": 0, "true_claims": 0, "false_claims": 0,
            "uncertain_claims": 0, "average_confidence": 0.0,
            "evidence_coverage": 0.0, "source_count": 0,
            "scorable": False,
            "scoring_explanation": (
                "No verifiable factual claims were extracted; the scores above "
                "are placeholders, not a measured result."
            ),
        }

    true_count = sum(claim.get("verdict") == "TRUE" for claim in claims)
    false_count = sum(claim.get("verdict") == "FALSE" for claim in claims)
    uncertain_count = total - true_count - false_count
    average_confidence = sum(float(claim.get("confidence") or 0.0) for claim in claims) / total
    source_count = sum(len(claim.get("evidence") or []) for claim in claims)
    overall = verification.get("overall") or {}
    coverage = float(overall.get("evidence_coverage") or 0.0)

    # True=+1, uncertain=+0.20 (not false), false=-1.0. This makes a
    # contradicted answer decisively worse while retaining uncertainty.
    accuracy = _clamp(100 * (true_count + 0.20 * uncertain_count - false_count) / total)
    evidence = _clamp(coverage * 100)
    confidence = _clamp(average_confidence * 100)
    # Strong contradiction must hurt more than missing evidence. The coverage
    # term remains useful, but cannot make a confidently false answer appear
    # more reliable than an answer that is simply still uncertain.
    false_penalty = 35.0 * false_count / total
    overall_score = _clamp(0.60 * accuracy + 0.25 * evidence + 0.15 * confidence - false_penalty)
    explanation = (
        f"{true_count}/{total} claims supported, {false_count} contradicted, "
        f"{uncertain_count} uncertain; {evidence:.0f}% evidence coverage."
    )
    return {
        "accuracy_score": round(accuracy, 2),
        "evidence_score": round(evidence, 2),
        "confidence_score": round(confidence, 2),
        "overall_score": round(overall_score, 2),
        "total_claims": total, "true_claims": true_count,
        "false_claims": false_count, "uncertain_claims": uncertain_count,
        "average_confidence": round(average_confidence, 4),
        "evidence_coverage": round(coverage, 4),
        "source_count": source_count,
        "scorable": True,
        "scoring_explanation": explanation,
    }


class ModelComparisonOrchestrator:
    """Generate same-question answers and compare existing verifier results."""

    def __init__(self, response_verifier: Any, models: Iterable[ModelDefinition]):
        self.response_verifier = response_verifier
        self.models = list(models)

    def compare(self, question: str) -> Dict[str, Any]:
        if not isinstance(question, str) or not question.strip():
            raise ValueError("Question cannot be empty.")
        question = question.strip()
        model_results: List[Dict[str, Any]] = []

        for definition in self.models:
            try:
                # Every configured runner receives this exact normalized value.
                answer = definition.generate(question)
                if not isinstance(answer, str) or not answer.strip():
                    raise RuntimeError("Model returned an empty answer")
                verification = self.response_verifier.verify(answer)
                scores = score_verified_answer(verification)
                claims = verification.get("claims", [])
                retrieval_statuses = [claim.get("retrieval_status") for claim in claims]
                # Completion of generation is distinct from completion of
                # evidence retrieval: expose a provider outage honestly.
                verification_status = (
                    "PROVIDER_BLOCKED"
                    if retrieval_statuses and all(status == "PROVIDER_BLOCKED" for status in retrieval_statuses)
                    else "COMPLETED"
                )
                model_results.append({
                    "model": definition.name, "model_key": definition.key,
                    "status": "verified", "answer": answer,
                    "verification_status": verification_status,
                    "claims": claims,
                    "verified_response": verification.get("verified_response", ""),
                    "overall": verification.get("overall", {}),
                    **scores,
                })
            except Exception as exc:
                model_results.append({
                    "model": definition.name, "model_key": definition.key,
                    "status": "unavailable", "answer": None, "claims": [],
                    "overall_score": None,
                    "error_category": _provider_error_category(exc),
                    "error": f"{type(exc).__name__}: {exc}",
                })

        available = [item for item in model_results if item["status"] == "verified"]
        available.sort(
            key=lambda item: (item["overall_score"], item["accuracy_score"], item["evidence_score"]),
            reverse=True,
        )
        for rank, item in enumerate(available, start=1):
            item["rank"] = rank
        ranking = [
            {"rank": item["rank"], "model": item["model"], "model_key": item["model_key"], "score": item["overall_score"]}
            for item in available
        ]
        winner = available[0] if available else None
        summary = (
            f"{winner['model']} ranked first with an independently verified score of {winner['overall_score']:.1f}."
            if winner else "No model answer could be generated and verified."
        )
        return {
            "question": question, "models": model_results, "ranking": ranking,
            "best_model": winner["model"] if winner else None,
            "best_model_key": winner["model_key"] if winner else None,
            "best_answer": winner["answer"] if winner else None,
            "best_result": winner, "comparison_summary": summary,
            "telemetry": {"configured_models": len(self.models), "available_models": len(available), "unavailable_models": len(self.models) - len(available)},
        }
