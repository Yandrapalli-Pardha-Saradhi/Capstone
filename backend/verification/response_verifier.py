"""API-facing orchestration around the existing Tavily web verifier."""
from __future__ import annotations

import logging
import os
from typing import Any, Dict, List

from backend.verification.claim_extractor import ClaimExtractor
from backend.web_retrieval import aggregate_response_verdict, search_claims


logger = logging.getLogger(__name__)


class ResponseVerifier:
    """Turn one AI response into structured claim results and readable output."""

    def __init__(self, claim_extractor: ClaimExtractor, max_response_chars: int = 12000):
        self.claim_extractor = claim_extractor
        self.max_response_chars = max_response_chars

    @staticmethod
    def _source(item: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "title": item.get("title", ""),
            "url": item.get("url", ""),
            "source": item.get("source", ""),
            "source_quality": item.get("source_quality"),
            "source_quality_tier": item.get("source_quality_tier", "UNKNOWN"),
            "source_quality_reason": item.get("source_quality_reason", ""),
            "evidence_label": item.get("evidence_label", "IRRELEVANT"),
            "evidence_basis": item.get("evidence_basis") or item.get("text", ""),
            "snippet": item.get("snippet", ""),
            "evidence_score": item.get("evidence_score", 0.0),
            "tavily_score": item.get("tavily_score"),
        }

    @staticmethod
    def _verified_response(claims: List[Dict[str, Any]]) -> str:
        lines: List[str] = []
        labels = {"TRUE": "VERIFIED", "FALSE": "FALSE", "UNCERTAIN": "UNCERTAIN"}
        for item in claims:
            verdict = item.get("verdict", "UNCERTAIN")
            lines.append(f"{item.get('claim', '')} [{labels.get(verdict, 'UNCERTAIN')}]")
            if verdict == "FALSE":
                correction = next(
                    (source.get("evidence_basis") for source in item.get("contradicting_sources", []) if source.get("evidence_basis")),
                    "",
                )
                if correction:
                    lines.append(f"Correction: {correction}")
            elif verdict == "UNCERTAIN":
                lines.append("Available evidence was insufficient to verify this specific claim.")
        return "\n\n".join(lines)

    def verify(self, response: str) -> Dict[str, Any]:
        if not isinstance(response, str) or not response.strip():
            raise ValueError("Response cannot be empty.")
        if len(response) > self.max_response_chars:
            raise ValueError(f"Response exceeds the {self.max_response_chars} character limit.")

        extracted = self.claim_extractor.extract_claims(response)
        if not extracted:
            overall = aggregate_response_verdict([])
            return {
                "original_response": response,
                "claims": [],
                "overall": overall,
                "verified_response": "No independently verifiable factual claims were found.",
                "message": "No verifiable factual claims were extracted.",
            }

        # The existing retriever intentionally searches sequentially to respect
        # its provider request delay and avoid duplicate Tavily work.
        raw_results = search_claims(extracted)
        claims: List[Dict[str, Any]] = []
        for index, result in enumerate(raw_results, start=1):
            evidence = [self._source(item) for item in result.get("results", [])]
            verdict_detail = result.get("verdict") or {}
            if os.getenv("VERIFICATION_TRACE", "").lower() in {"1", "true", "yes"}:
                logger.info(
                    "claim=%r verdict=%s confidence=%s evidence=%d supporting=%s contradicting=%s status=%s",
                    result.get("claim", extracted[index - 1]),
                    verdict_detail.get("verdict", "UNCERTAIN"),
                    verdict_detail.get("confidence", 0.0),
                    len(evidence),
                    verdict_detail.get("supporting_sources", 0),
                    verdict_detail.get("contradicting_sources", 0),
                    result.get("retrieval_status", "NO_RESULTS"),
                )
            claims.append({
                "claim_id": f"claim_{index}",
                "claim": result.get("claim", extracted[index - 1]),
                "verdict": verdict_detail.get("verdict", "UNCERTAIN"),
                "confidence": verdict_detail.get("confidence", 0.0),
                "evidence": evidence,
                "supporting_sources": [item for item in evidence if item["evidence_label"] == "SUPPORTS"],
                "contradicting_sources": [item for item in evidence if item["evidence_label"] == "CONTRADICTS"],
                "retrieval_status": result.get("retrieval_status", "NO_RESULTS"),
                "retrieval_telemetry": result.get("retrieval_telemetry", {}),
                "errors": result.get("errors", []),
                "queries": result.get("queries", []),
            })

        return {
            "original_response": response,
            "claims": claims,
            "overall": aggregate_response_verdict(raw_results),
            "verified_response": self._verified_response(claims),
        }
