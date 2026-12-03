import re

from transformers import pipeline


# ============================================================
# NLI MODEL
# ============================================================

MODEL_NAME = "cross-encoder/nli-deberta-v3-small"

print()
print("=" * 70)
print("LOADING NLI MODEL")
print("=" * 70)

print(f"Model: {MODEL_NAME}")

classifier = pipeline(
    "text-classification",
    model=MODEL_NAME,
    tokenizer=MODEL_NAME,
    top_k=None
)

print("NLI model loaded successfully.")


# ============================================================
# LABEL NORMALIZATION
# ============================================================

def normalize_label(label):

    label = label.upper()

    if "ENTAIL" in label:
        return "SUPPORTS"

    if "CONTRAD" in label:
        return "REFUTES"

    if "NEUTRAL" in label:
        return "NOT ENOUGH INFO"

    return "UNKNOWN"


# ============================================================
# TOKENIZATION
# ============================================================

STOP_WORDS = {
    "the", "a", "an",
    "is", "was", "were", "are",
    "be", "been", "being",
    "for", "of", "to",
    "in", "on", "at",
    "and", "or",
    "with", "by", "from",
    "as", "who", "what",
    "when", "where", "how",
    "did", "does", "do"
}


def tokenize(text):

    return re.findall(
        r"[A-Za-z0-9]+",
        text.lower()
    )


def important_words(text):

    words = tokenize(text)

    return [
        word
        for word in words
        if word not in STOP_WORDS
        and len(word) > 2
    ]


# ============================================================
# NUMBER / YEAR EXTRACTION
# ============================================================

def extract_numbers(text):

    return set(
        re.findall(
            r"\b\d{3,4}\b",
            text
        )
    )


# ============================================================
# CLAIM-EVIDENCE ANALYSIS
# ============================================================

def analyze_claim_evidence(
    claim,
    evidence
):

    claim_words = set(
        important_words(claim)
    )

    evidence_words = set(
        important_words(evidence)
    )

    if not claim_words:

        return {
            "coverage": 0.0,
            "number_match": True,
            "number_conflict": False
        }

    # --------------------------------------------------------
    # WORD COVERAGE
    # --------------------------------------------------------

    matched_words = (
        claim_words &
        evidence_words
    )

    coverage = (
        len(matched_words) /
        len(claim_words)
    )

    # --------------------------------------------------------
    # NUMBER / YEAR ANALYSIS
    # --------------------------------------------------------

    claim_numbers = extract_numbers(
        claim
    )

    evidence_numbers = extract_numbers(
        evidence
    )

    number_match = True
    number_conflict = False

    if claim_numbers:

        number_match = bool(
            claim_numbers &
            evidence_numbers
        )

        # If claim contains a year/number and
        # evidence contains a different number,
        # that can be a contradiction.

        if evidence_numbers:

            if not (
                claim_numbers &
                evidence_numbers
            ):

                number_conflict = True

    return {

        "coverage":
            round(
                coverage,
                4
            ),

        "number_match":
            number_match,

        "number_conflict":
            number_conflict
    }


# ============================================================
# VERIFY ONE CLAIM + ONE EVIDENCE
# ============================================================

def verify_claim(
    claim,
    evidence
):

    result = classifier(
        {
            "text": claim,
            "text_pair": evidence
        }
    )

    if result and isinstance(
        result[0],
        list
    ):

        result = result[0]

    predictions = []

    for item in result:

        label = normalize_label(
            item["label"]
        )

        predictions.append({

            "label":
                label,

            "score":
                float(
                    item["score"]
                ),

            "raw_label":
                item["label"]
        })

    predictions.sort(
        key=lambda x:
            x["score"],
        reverse=True
    )

    best = predictions[0]

    analysis = analyze_claim_evidence(
        claim,
        evidence
    )

    return {

        "label":
            best["label"],

        "score":
            best["score"],

        "predictions":
            predictions,

        "analysis":
            analysis
    }


# ============================================================
# VERIFY MULTIPLE EVIDENCE PASSAGES
# ============================================================

def verify_claim_with_evidence(
    claim,
    evidence_list
):

    results = []

    for evidence in evidence_list:

        nli_result = verify_claim(
            claim,
            evidence["text"]
        )

        results.append({

            "page_id":
                evidence.get(
                    "page_id"
                ),

            "sentence_id":
                evidence.get(
                    "sentence_id"
                ),

            "text":
                evidence["text"],

            "semantic_score":
                float(
                    evidence.get(
                        "semantic_score",
                        0.0
                    )
                ),

            "nli":
                nli_result
        })

    return results


# ============================================================
# AGGREGATE VERDICT
# ============================================================

def aggregate_verdict(
    verification_results
):

    if not verification_results:

        return {

            "verdict":
                "NOT ENOUGH INFO",

            "confidence":
                0.0,

            "support_score":
                0.0,

            "refute_score":
                0.0,

            "nei_score":
                1.0
        }

    support_candidates = []
    refute_candidates = []
    nei_candidates = []

    # --------------------------------------------------------
    # PROCESS EACH EVIDENCE
    # --------------------------------------------------------

    for result in verification_results:

        semantic_score = float(
            result.get(
                "semantic_score",
                0.0
            )
        )

        nli = result["nli"]

        analysis = nli[
            "analysis"
        ]

        coverage = analysis[
            "coverage"
        ]

        number_match = analysis[
            "number_match"
        ]

        number_conflict = analysis[
            "number_conflict"
        ]

        predictions = nli[
            "predictions"
        ]

        support_probability = 0.0
        refute_probability = 0.0
        nei_probability = 0.0

        for prediction in predictions:

            if prediction["label"] == "SUPPORTS":

                support_probability = (
                    prediction["score"]
                )

            elif prediction["label"] == "REFUTES":

                refute_probability = (
                    prediction["score"]
                )

            elif prediction["label"] == "NOT ENOUGH INFO":

                nei_probability = (
                    prediction["score"]
                )

        # ----------------------------------------------------
        # EVIDENCE RELEVANCE
        # ----------------------------------------------------

        relevance = (
            0.5 * semantic_score
            +
            0.5 * coverage
        )

        # ----------------------------------------------------
        # SUPPORT
        # ----------------------------------------------------

        support_score = (
            relevance *
            support_probability
        )

        # If the claim contains a number/year,
        # supporting evidence must contain it too.

        

        if not number_match:

            support_score *= 0.25

        # ----------------------------------------------------
        # REFUTE
        # ----------------------------------------------------

        refute_score = (
            relevance *
            refute_probability
        )

        # A number conflict strengthens REFUTES.

        if number_conflict:

            refute_score = max(
                refute_score,
                relevance * 0.90
            )

        # ----------------------------------------------------
        # NEI
        # ----------------------------------------------------

        nei_score = (
            relevance *
            nei_probability
        )

        # If the evidence doesn't contain enough
        # important claim information, NEI is preferred.

        if coverage < 0.45:

            nei_score = max(
                nei_score,
                0.80
            )

        support_candidates.append(
            support_score
        )

        refute_candidates.append(
            refute_score
        )

        nei_candidates.append(
            nei_score
        )

    # --------------------------------------------------------
    # BEST SCORES
    # --------------------------------------------------------

    support_score = max(
        support_candidates
    )

    refute_score = max(
        refute_candidates
    )

    nei_score = max(
        nei_candidates
    )

    # --------------------------------------------------------
    # FINAL DECISION
    # --------------------------------------------------------

    if (
        support_score < 0.35
        and
        refute_score < 0.35
    ):

        verdict = (
            "NOT ENOUGH INFO"
        )

        confidence = nei_score

    elif support_score >= refute_score:

        verdict = "SUPPORTS"

        confidence = support_score

    else:

        verdict = "REFUTES"

        confidence = refute_score

    return {

        "verdict":
            verdict,

        "confidence":
            round(
                confidence,
                4
            ),

        "support_score":
            round(
                support_score,
                4
            ),

        "refute_score":
            round(
                refute_score,
                4
            ),

        "nei_score":
            round(
                nei_score,
                4
            )
    }