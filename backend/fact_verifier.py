from backend.retrieval import search

from backend.nli_verifier import (
    verify_claim,
    aggregate_verdict
)


# ============================================================
# VERIFY ONE CLAIM
# ============================================================

def verify_fact(claim):

    # --------------------------------------------------------
    # STEP 1: RETRIEVE TOP EVIDENCE
    # --------------------------------------------------------

    evidence = search(claim)

    if not evidence:

        return {
            "claim": claim,
            "verdict": "NOT ENOUGH INFO",
            "confidence": 0.0,
            "support_score": 0.0,
            "refute_score": 0.0,
            "nei_score": 0.0,
            "evidence": []
        }

    # --------------------------------------------------------
    # STEP 2: NLI
    # --------------------------------------------------------

    verification_results = []

    for item in evidence:

        nli_result = verify_claim(
            claim,
            item["text"]
        )

        verification_results.append({

            "page_id":
                item["page_id"],

            "sentence_id":
                item["sentence_id"],

            "text":
                item["text"],

            "semantic_score":
                item["semantic_score"],

            "nli":
                nli_result
        })

    # --------------------------------------------------------
    # STEP 3: AGGREGATE
    # --------------------------------------------------------

    final_result = aggregate_verdict(
        verification_results
    )

    # --------------------------------------------------------
    # STEP 4: RETURN
    # --------------------------------------------------------

    return {

        "claim":
            claim,

        "verdict":
            final_result["verdict"],

        "confidence":
            final_result["confidence"],

        "support_score":
            final_result["support_score"],

        "refute_score":
            final_result["refute_score"],

        "nei_score":
            final_result["nei_score"],

        "evidence":
            verification_results
    }