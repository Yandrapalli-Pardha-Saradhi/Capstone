"""Deterministic, auditable claim alignment for the research benchmark.

This module aligns model-generated claims with the frozen ground-truth claims
of ``evaluate/research_benchmark/dataset.jsonl``.  It is deliberately
rule-based:

* no LLM is used as a correctness judge,
* no network access occurs,
* every alignment decision can be reproduced from the inputs alone.

Alignment protocol
------------------
1. Both sides are tokenised and reduced to *content* tokens (stopwords and
   negation words are dropped so that a sentence which *denies* a proposition
   still recognisably matches that proposition).
2. Every (model claim, ground-truth claim) pair receives a similarity score in
   ``[0, 1]`` combining token F1 with a containment term (so a long answer
   sentence that restates a short claim still matches).
3. Candidate pairs at or above ``match_threshold`` are assigned greedily,
   highest score first, under a strict **one-to-one** constraint: each model
   claim maps to at most one ground-truth claim and vice versa.  A model
   claim is never silently mapped onto multiple ground-truth claims.
4. An assigned pair is flagged ``AMBIGUOUS`` when a credible alternative
   (itself at or above threshold) scores within ``ambiguity_margin`` of the
   winning score.  Ambiguous pairs are still recorded (they are evidence),
   but consumers can separate them from clean ``MATCH``es.
5. Ground-truth claims left unassigned are ``OMITTED``; model claims left
   unassigned are ``NO_MATCH`` (assertions that match no benchmark claim -
   i.e. the coverage/hallucination signal).

Statuses
--------
``MATCH``      confident one-to-one alignment.
``AMBIGUOUS``  one-to-one alignment whose runner-up is nearly as good.
``NO_MATCH``   model claim aligned to nothing.
``OMITTED``    ground-truth claim aligned to nothing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence

MATCH = "MATCH"
NO_MATCH = "NO_MATCH"
AMBIGUOUS = "AMBIGUOUS"
OMITTED = "OMITTED"

ALL_STATUSES = (MATCH, AMBIGUOUS, NO_MATCH, OMITTED)

DEFAULT_MATCH_THRESHOLD = 0.50
DEFAULT_AMBIGUITY_MARGIN = 0.07

# Function words (including negation words - matching must survive negation:
# "X is not Y" still talks about the proposition "X is Y").
_STOPWORDS = frozenset(
    """
    a an and are as at be been being but by can could did do does doing done
    had has have he her hers him his how i if in into is it its may might must
    nor not of on or our ours she should so than that the their theirs them
    then there these they this those through to too under until up very was
    we were what when where which while who whom why will with would you your
    yours
    """.split()
)

_APOSTROPHE_VARIANTS = str.maketrans({"’": "'", "‘": "'", "´": "'"})
_PUNCT_TO_SPACE = str.maketrans({c: " " for c in "!\"#$%&()*+,-./:;<=>?@[\\]^_`{|}~"})
_WORD_RE = re.compile(r"[a-z0-9]+")
_POSSESSIVE_RE = re.compile(r"'s\b")
_NT_RE = re.compile(r"(\w+)n't\b")


def normalise_text(text: str) -> str:
    """Lowercase, de-punctuate and expand negation contractions."""
    lowered = (text or "").lower().translate(_APOSTROPHE_VARIANTS)
    lowered = _POSSESSIVE_RE.sub("", lowered)
    lowered = lowered.replace("cannot", "can not")
    lowered = lowered.replace("can't", "can not")
    lowered = _NT_RE.sub(r"\1 not", lowered)
    return lowered.translate(_PUNCT_TO_SPACE)


def tokenize(text: str) -> List[str]:
    """All lowercase word/number tokens of ``text``."""
    return _WORD_RE.findall(normalise_text(text))


def content_tokens(text: str) -> List[str]:
    """Tokens used for similarity: stopwords dropped, single letters dropped
    unless they are digits (so ``8,848.86`` keeps its numeric parts)."""
    kept = []
    for token in tokenize(text):
        if token in _STOPWORDS:
            continue
        if len(token) == 1 and not token.isdigit():
            continue
        kept.append(token)
    return kept


def token_f1(predicted: Sequence[str], reference: Sequence[str]) -> float:
    """Set-based F1 between two content-token sequences."""
    pred_set, ref_set = set(predicted), set(reference)
    if not pred_set or not ref_set:
        return 0.0
    overlap = len(pred_set & ref_set)
    if overlap == 0:
        return 0.0
    precision = overlap / len(pred_set)
    recall = overlap / len(ref_set)
    if precision + recall == 0:
        return 0.0
    return 2.0 * precision * recall / (precision + recall)


def _as_model_claim(raw: Any, index: int) -> "ModelClaim":
    if isinstance(raw, str):
        return ModelClaim(text=raw, label=None, index=index)
    if isinstance(raw, dict):
        text = raw.get("text") or raw.get("claim") or ""
        return ModelClaim(text=text, label=raw.get("label"), index=index)
    raise TypeError(f"Unsupported model claim type: {type(raw)!r}")


def _as_gt_claim(raw: Any) -> "GroundTruthClaim":
    if isinstance(raw, str):
        return GroundTruthClaim(claim_id="", text=raw, label="")
    if isinstance(raw, dict):
        text = raw.get("text") or raw.get("claim") or ""
        return GroundTruthClaim(
            claim_id=str(raw.get("claim_id", "")),
            text=text,
            label=str(raw.get("label", "")),
        )
    raise TypeError(f"Unsupported ground-truth claim type: {type(raw)!r}")


@dataclass
class ModelClaim:
    text: str
    label: Optional[str]
    index: int


@dataclass
class GroundTruthClaim:
    claim_id: str
    text: str
    label: str


@dataclass
class AlignmentPair:
    """One alignment outcome row."""

    status: str
    model_index: int  # -1 for OMITTED rows
    model_text: str  # "" for OMITTED rows
    predicted_label: Optional[str]
    gt_claim_id: Optional[str]  # None for NO_MATCH rows
    gt_label: Optional[str]
    score: float
    alternatives: Dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "model_index": self.model_index,
            "model_text": self.model_text,
            "predicted_label": self.predicted_label,
            "gt_claim_id": self.gt_claim_id,
            "gt_label": self.gt_label,
            "score": round(self.score, 6),
            "alternatives": {k: round(v, 6) for k, v in self.alternatives.items()},
        }


@dataclass
class AlignmentResult:
    pairs: List[AlignmentPair]
    match_threshold: float
    ambiguity_margin: float

    @property
    def matched(self) -> List[AlignmentPair]:
        return [p for p in self.pairs if p.status in (MATCH, AMBIGUOUS)]

    @property
    def omitted(self) -> List[AlignmentPair]:
        return [p for p in self.pairs if p.status == OMITTED]

    @property
    def unmatched_model(self) -> List[AlignmentPair]:
        return [p for p in self.pairs if p.status == NO_MATCH]

    @property
    def ambiguous(self) -> List[AlignmentPair]:
        return [p for p in self.pairs if p.status == AMBIGUOUS]

    def summary(self) -> Dict[str, Any]:
        total_gt = len(self.matched) + len(self.omitted)
        return {
            "gt_claims": total_gt,
            "model_claims": len(self.matched) + len(self.unmatched_model),
            "matched": len(self.matched),
            "ambiguous": len(self.ambiguous),
            "omitted": len(self.omitted),
            "no_match": len(self.unmatched_model),
            "match_rate": (len(self.matched) / total_gt) if total_gt else 0.0,
        }



def claim_similarity(model_text: str, ground_truth_text: str) -> float:
    """Similarity in ``[0, 1]`` between a model claim and a benchmark claim.

    Combines content-token F1 with a containment-weighted term so that a long
    answer sentence which fully restates a short benchmark claim still clears
    the match threshold.
    """
    pred = content_tokens(model_text)
    ref = content_tokens(ground_truth_text)
    if not pred or not ref:
        return 0.0
    pred_set, ref_set = set(pred), set(ref)
    overlap = len(pred_set & ref_set)
    if overlap == 0:
        return 0.0
    precision = overlap / len(pred_set)
    recall = overlap / len(ref_set)
    containment_score = 0.55 * recall + 0.20 * precision
    return max(token_f1(pred, ref), containment_score)


def align_claims(
    model_claims: Iterable[Any],
    ground_truth_claims: Iterable[Any],
    match_threshold: float = DEFAULT_MATCH_THRESHOLD,
    ambiguity_margin: float = DEFAULT_AMBIGUITY_MARGIN,
) -> AlignmentResult:
    """One-to-one deterministic alignment of model claims to benchmark claims.

    ``model_claims`` items may be strings or dicts with ``text``/``claim``
    and an optional predicted ``label``; ``ground_truth_claims`` items may be
    strings or dicts with ``text``/``claim``, ``claim_id`` and ``label``.
    """
    model = [_as_model_claim(raw, index) for index, raw in enumerate(model_claims)]
    ground_truth = [_as_gt_claim(raw) for raw in ground_truth_claims]

    # Full score matrix (rows: model claims, columns: gt claims).
    scores: List[List[float]] = [
        [claim_similarity(m.text, g.text) for g in ground_truth] for m in model
    ]

    candidates: List[tuple] = []
    for i in range(len(model)):
        for j in range(len(ground_truth)):
            if scores[i][j] >= match_threshold:
                candidates.append((-scores[i][j], i, j))
    candidates.sort()

    assigned_model: Dict[int, int] = {}
    assigned_gt: Dict[int, int] = {}
    for _neg_score, i, j in candidates:
        if i in assigned_model or j in assigned_gt:
            continue
        assigned_model[i] = j
        assigned_gt[j] = i

    pairs: List[AlignmentPair] = []

    for i in sorted(assigned_model):
        j = assigned_model[i]
        score = scores[i][j]
        # Runner-up evidence on both sides (credible = above threshold).
        alt_gt = {
            ground_truth[k].claim_id or f"gt_{k}": scores[i][k]
            for k in range(len(ground_truth))
            if k != j and scores[i][k] >= match_threshold
        }
        alt_model = {
            f"model_{m}": scores[m][j]
            for m in range(len(model))
            if m != i and scores[m][j] >= match_threshold
        }
        alternatives = {**alt_gt, **alt_model}
        best_alternative = max(alternatives.values()) if alternatives else 0.0
        ambiguous = bool(alternatives) and (score - best_alternative) < ambiguity_margin
        pairs.append(
            AlignmentPair(
                status=AMBIGUOUS if ambiguous else MATCH,
                model_index=i,
                model_text=model[i].text,
                predicted_label=model[i].label,
                gt_claim_id=ground_truth[j].claim_id or None,
                gt_label=ground_truth[j].label or None,
                score=score,
                alternatives=alternatives,
            )
        )

    for i in range(len(model)):
        if i not in assigned_model:
            pairs.append(
                AlignmentPair(
                    status=NO_MATCH,
                    model_index=i,
                    model_text=model[i].text,
                    predicted_label=model[i].label,
                    gt_claim_id=None,
                    gt_label=None,
                    score=0.0,
                )
            )

    for j in range(len(ground_truth)):
        if j not in assigned_gt:
            pairs.append(
                AlignmentPair(
                    status=OMITTED,
                    model_index=-1,
                    model_text="",
                    predicted_label=None,
                    gt_claim_id=ground_truth[j].claim_id or None,
                    gt_label=ground_truth[j].label or None,
                    score=0.0,
                )
            )

    pairs.sort(
        key=lambda p: (
            0 if p.status in (MATCH, AMBIGUOUS) else 1,
            p.model_index,
            p.gt_claim_id or "",
        )
    )
    return AlignmentResult(
        pairs=pairs,
        match_threshold=match_threshold,
        ambiguity_margin=ambiguity_margin,
    )

