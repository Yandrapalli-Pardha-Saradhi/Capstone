"""Phase 7 - Response-level scoring for the AI Response Verification System.

This module deliberately does NOT use another LLM to judge credibility. It consumes
claim-level verdicts produced by backend.web_retrieval and turns them into auditable
response-level metrics and model comparisons.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        value = float(value)
        if value != value:  # NaN
            return default
        return value
    except (TypeError, ValueError):
        return default


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _claim_verdict(item: Dict[str, Any]) -> str:
    verdict = item.get("verdict", {}) or {}
    value = verdict.get("verdict", "UNCERTAIN")
    return value if value in {"TRUE", "FALSE", "UNCERTAIN"} else "UNCERTAIN"


def _claim_confidence(item: Dict[str, Any]) -> float:
    return _clamp(_safe_float((item.get("verdict", {}) or {}).get("confidence"), 0.0))


def _claim_evidence_coverage(item: Dict[str, Any]) -> float:
    """Return 0..1 coverage for one claim.

    A claim is considered covered when its verifier has at least one supporting or
    contradicting source. Uncertain claims with actual evidence still receive
    partial coverage; completely ungrounded claims receive zero.
    """
    verdict = item.get("verdict", {}) or {}
    support = int(verdict.get("supporting_sources", 0) or 0)
    contradiction = int(verdict.get("contradicting_sources", 0) or 0)
    if support + contradiction > 0:
        return 1.0

    # Some versions expose evidence only at the result level.
    results = item.get("results") or []
    grounded = sum(
        1 for result in results
        if result.get("evidence_label") in {"SUPPORTS", "CONTRADICTS"}
    )
    if grounded:
        return 1.0

    # CONTEXT/IRRELEVANT evidence means retrieval happened, but the claim wasn't
    # actually grounded. Give partial credit for retrieval visibility.
    if results:
        return 0.25
    return 0.0


def score_claim_results(claim_results: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute auditable response-level metrics from claim verification results."""
    claims = list(claim_results or [])
    total = len(claims)

    if total == 0:
        return {
            "verdict": "UNCERTAIN",
            "credibility_score": 0.0,
            "credibility_percent": 0.0,
            "factuality_score": 0.0,
            "factuality_percent": 0.0,
            "evidence_coverage": 0.0,
            "evidence_coverage_percent": 0.0,
            "supported_claims": 0,
            "contradicted_claims": 0,
            "uncertain_claims": 0,
            "total_claims": 0,
            "weighted_supported": 0.0,
            "weighted_contradicted": 0.0,
            "weighted_uncertain": 0.0,
        }

    supported = contradicted = uncertain = 0
    weighted_supported = weighted_contradicted = weighted_uncertain = 0.0
    confidence_sum = 0.0
    coverage_sum = 0.0

    for item in claims:
        label = _claim_verdict(item)
        confidence = _claim_confidence(item)
        coverage_sum += _claim_evidence_coverage(item)
        confidence_sum += confidence

        if label == "TRUE":
            supported += 1
            weighted_supported += confidence
        elif label == "FALSE":
            contradicted += 1
            weighted_contradicted += confidence
        else:
            uncertain += 1
            weighted_uncertain += confidence

    # Factuality is deliberately not a naive TRUE/total ratio. A high-confidence
    # contradiction is more important than an uncertain claim.
    weighted_total = weighted_supported + weighted_contradicted + weighted_uncertain
    if total <= 0:
        factuality = 0.0
    else:
        # Normalize against the number of claims so model comparison preserves
        # the verifier's confidence instead of making every TRUE claim equal to 1.
        factuality = _clamp(
            (weighted_supported + 0.5 * weighted_uncertain) / total
        )

    evidence_coverage = _clamp(coverage_sum / total)

    # Credibility combines factuality and whether the response's claims actually
    # have evidence. Evidence coverage is a quality signal, not a truth signal.
    credibility = _clamp(0.75 * factuality + 0.25 * evidence_coverage)

    # Conservative categorical verdict.
    if contradicted > supported and contradicted >= max(1, total / 2):
        verdict = "LOW_CREDIBILITY"
    elif (
        supported >= max(1, (total + 1) // 2)
        and contradicted == 0
        and evidence_coverage >= 0.75
    ):
        verdict = "HIGH_CREDIBILITY"
    elif supported > contradicted:
        verdict = "MODERATE_CREDIBILITY"
    elif contradicted > supported:
        verdict = "LOW_CREDIBILITY"
    else:
        verdict = "UNCERTAIN"

    return {
        "verdict": verdict,
        "credibility_score": round(credibility, 4),
        "credibility_percent": round(credibility * 100, 2),
        "factuality_score": round(factuality, 4),
        "factuality_percent": round(factuality * 100, 2),
        "evidence_coverage": round(evidence_coverage, 4),
        "evidence_coverage_percent": round(evidence_coverage * 100, 2),
        "supported_claims": supported,
        "contradicted_claims": contradicted,
        "uncertain_claims": uncertain,
        "total_claims": total,
        "weighted_supported": round(weighted_supported, 4),
        "weighted_contradicted": round(weighted_contradicted, 4),
        "weighted_uncertain": round(weighted_uncertain, 4),
        "average_claim_confidence": round(confidence_sum / total, 4),
    }


def verify_response_with_existing_engine(
    response: str,
    claim_extractor: Any,
) -> Dict[str, Any]:
    """Use the existing web verifier, then add Phase-7 response metrics."""
    # Imported lazily so this scoring module can be unit-tested without importing
    # the full web-retrieval module until it is actually needed.
    from backend.web_retrieval import verify_ai_response

    verified = verify_ai_response(response, claim_extractor=claim_extractor)
    if verified.get("error"):
        verified["response_score"] = score_claim_results([])
        return verified

    score = score_claim_results(verified.get("claims", []))
    verified["response_score"] = score
    # Keep the original verifier result intact for backwards compatibility.
    return verified


def compare_model_results(model_results: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Compare verified model responses without using another LLM."""
    models: Dict[str, Dict[str, Any]] = {}

    for name, result in (model_results or {}).items():
        score = result.get("response_score")
        if not isinstance(score, dict):
            score = score_claim_results(result.get("claims", []))

        models[name] = {
            "verdict": score.get("verdict", "UNCERTAIN"),
            "credibility_score": _safe_float(score.get("credibility_score")),
            "credibility_percent": _safe_float(score.get("credibility_percent")),
            "factuality_score": _safe_float(score.get("factuality_score")),
            "factuality_percent": _safe_float(score.get("factuality_percent")),
            "evidence_coverage": _safe_float(score.get("evidence_coverage")),
            "evidence_coverage_percent": _safe_float(score.get("evidence_coverage_percent")),
            "supported_claims": int(score.get("supported_claims", 0) or 0),
            "contradicted_claims": int(score.get("contradicted_claims", 0) or 0),
            "uncertain_claims": int(score.get("uncertain_claims", 0) or 0),
            "total_claims": int(score.get("total_claims", 0) or 0),
        }

    ranked = sorted(
        models.items(),
        key=lambda pair: (
            pair[1]["factuality_score"],
            pair[1]["credibility_score"],
            pair[1]["evidence_coverage"],
        ),
        reverse=True,
    )

    if not ranked:
        best_model = None
        ranking = []
    else:
        best_score = ranked[0][1]["factuality_score"]
        tied = [name for name, data in ranked if abs(data["factuality_score"] - best_score) < 1e-9]
        best_model = tied[0] if len(tied) == 1 else None
        ranking = [name for name, _ in ranked]

    return {
        "models": models,
        "ranking": ranking,
        "most_credible_model": best_model,
        "tie": best_model is None and bool(ranked),
        "comparison_basis": [
            "factuality_score",
            "credibility_score",
            "evidence_coverage",
        ],
    }


def run_scoring_regression_tests() -> None:
    """Small deterministic tests that require no API calls."""
    def claim(verdict: str, confidence: float, support: int = 0, contradiction: int = 0):
        return {
            "verdict": {
                "verdict": verdict,
                "confidence": confidence,
                "supporting_sources": support,
                "contradicting_sources": contradiction,
            },
            "results": [],
        }

    strong_true = score_claim_results([
        claim("TRUE", 0.95, support=2),
        claim("TRUE", 0.90, support=2),
        claim("TRUE", 0.85, support=1),
    ])
    assert strong_true["verdict"] == "HIGH_CREDIBILITY"
    assert strong_true["factuality_score"] >= 0.9

    false_response = score_claim_results([
        claim("FALSE", 0.95, contradiction=2),
        claim("TRUE", 0.60, support=1),
        claim("FALSE", 0.90, contradiction=2),
    ])
    assert false_response["verdict"] == "LOW_CREDIBILITY"
    assert false_response["contradicted_claims"] == 2

    uncertain_response = score_claim_results([
        claim("UNCERTAIN", 0.0),
        claim("UNCERTAIN", 0.0),
    ])
    assert uncertain_response["verdict"] == "UNCERTAIN"
    assert uncertain_response["evidence_coverage"] == 0.0

    comparison = compare_model_results({
        "gpt": {"claims": [claim("TRUE", 0.9, support=1)]},
        "gemini": {"claims": [claim("TRUE", 0.98, support=2)]},
        "grok": {"claims": [claim("FALSE", 0.95, contradiction=2)]},
    })
    assert comparison["most_credible_model"] == "gemini"
    assert comparison["ranking"] == ["gemini", "gpt", "grok"]


if __name__ == "__main__":
    run_scoring_regression_tests()
    print("PHASE 7 RESPONSE SCORING REGRESSION TESTS: PASS")
