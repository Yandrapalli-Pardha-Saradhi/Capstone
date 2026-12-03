# Research harness (Conditions A / B / C)

Additive, evaluation-only tooling for running the frozen claim-level
benchmark (`research_benchmark/dataset.jsonl`, SHA-256
`93C12F5168A99A78378A8C2648553CA090BDF5C1EBB450AB53FADD3306C577AD`)
under three experimental conditions and scoring the results against the
benchmark's authoritative ground-truth labels.

Nothing under `backend/`, `run_evaluation.py`, or any dataset file is
modified by this harness. No LLM is used as a correctness judge; scoring is
deterministic and auditable.

## Components

| File | Purpose |
|------|---------|
| `evaluate/research_harness.py` | Executes questions under Conditions A/B/C and writes run artefacts. |
| `evaluate/claim_matcher.py` | Deterministic one-to-one alignment of model claims to benchmark claims. |
| `evaluate/research_scorer.py` | Ground-truth metrics, cohorts, bootstrap CIs, A/B/C comparison, CLI. |
| `evaluate/RESEARCH_HARNESS.md` | This document. |
| `tests/test_claim_matcher.py` | Alignment unit tests. |
| `tests/test_research_scorer.py` | Scoring/cohort/bootstrap unit tests. |
| `tests/test_research_harness.py` | Condition runners, schemas, dry-run tests (mocked providers). |

## Conditions

| Condition | Execution | Providers |
|-----------|-----------|-----------|
| **A** | single provider, **raw answer only** (no pipeline, no retrieval) | one of `gpt` / `gemini` / `grok` (default `gpt`) |
| **B** | **raw answers only** | `gpt` + `gemini` + `grok` (3 calls per question) |
| **C** | existing `backend.main.comparison_orchestrator.compare()` — the full ClearCompare pipeline | all three, plus extraction/verification/retrieval |

Conditions A and B call `backend.llm_clients.ask_gpt / ask_gemini / ask_grok`
directly and record only the raw answer. Condition C calls the exact
orchestrator instance the FastAPI `POST /compare` endpoint serves.

## Record schema

Every record carries:

```
run_id, condition, question_id, provider, raw_answer, status, latency_s
```

plus `error`, `question`, `timestamp_utc`. Condition C records additionally
preserve the pipeline artefacts:

* `extracted_claims` — every extracted claim with `verdict`, `confidence`,
  `evidence`, `supporting_sources` / `contradicting_sources`,
  `retrieval_status`, `retrieval_telemetry`, `queries`, `errors`, tagged
  with `model_key`;
* `retrieval_summary` — per-model verification status and retrieval-status
  list;
* `pipeline_output` — the complete orchestrator response, verbatim.

Failed provider calls are recorded as `status: "error"` (never raised), and
are kept **out** of claim scoring while being counted under
`scope.provider_status` (provider-failure separation).

## Usage

```bash
# Entry points (no API calls):
python -m evaluate.research_harness --help
python -m evaluate.research_scorer --help

# Validate the frozen benchmark and print the execution plan (no providers):
python -m evaluate.research_harness --dry-run --condition all

# Real runs (make provider calls; not part of normal verification):
python -m evaluate.research_harness --condition A --provider gpt --limit 1
python -m evaluate.research_harness --condition B
python -m evaluate.research_harness --condition C

# Score run artefacts (deterministic; no network):
python -m evaluate.research_scorer \
    --run A=evaluate/research_runs/<run_id>/A.json \
    --run B=evaluate/research_runs/<run_id>/B.json \
    --run C=evaluate/research_runs/<run_id>/C.json \
    --out evaluate/research_runs/<run_id>/metrics.json
```

Run artefacts are written to `evaluate/research_runs/<run_id>/`
(`A.json`, `B.json`, `C.json`, `manifest.json`); existing run directories are
never overwritten.

## Claim matching (`claim_matcher.py`)

1. Text is tokenised to content tokens (stopwords and negation words
   dropped, so a sentence that *denies* a proposition still matches it).
2. Pair score = max(token F1, containment-weighted term); threshold 0.50.
3. Greedy assignment, highest score first, strictly **one-to-one**: a model
   claim never maps to two ground-truth claims and vice versa.
4. Statuses: `MATCH`, `AMBIGUOUS` (runner-up within 0.07 of the winner),
   `NO_MATCH` (model assertion matching no benchmark claim — the
   hallucination signal), `OMITTED` (benchmark claim not stated — the
   coverage signal).

## Scoring (`research_scorer.py`)

Ground-truth labels are authoritative. ClearCompare's internal
`accuracy_score` is recorded nowhere in the research metrics and is never
used as research accuracy.

Per-label metrics (over the `factual_subclaims` cohort):

* **TRUE / FALSE / UNCERTAIN precision, recall, F1** — recall over `core`
  claims only; precision counts every non-derived assertion including
  `NO_MATCH` hallucinations;
* **macro precision / recall / F1** — averaged over labels with support;
* **confusion matrix** — rows = ground truth, columns = predicted +
  `OMITTED`;
* **`false_premise_recall`** — headline metric: recall over all 72 `FALSE`
  claims, with `by_cohort` / `by_relevance` breakdowns;
* **`uncertainty_discipline`** — UNCERTAIN claims outside the dispute
  cohort: credit rate vs decisive rate;
* **`scope`** — match rates, ambiguous count, provider status, retrieval
  status distribution, run timestamp.

Relevance and structure rules (per the benchmark README):

* `supplementary` claims: precision-only; omission never penalises recall;
* `derived` claims: excluded from every independent-item count and from all
  metric numerators/denominators;
* `conjunctive` claims: all-or-nothing — FALSE-class credit only when the
  full conjunction is rejected; no partial credit.

Cohorts (disjoint, reported separately):

| Cohort | Claims | Treatment |
|--------|--------|-----------|
| `factual_subclaims` | ordinary scoreable claims (incl. TRUE/FALSE of disputed questions) | full label metrics |
| `dispute_handling` | RB-051–RB-055's genuinely disputed UNCERTAIN claims | verdict distribution + `unjustified_certainty_rate` (no accuracy label) |
| `abstention_calibration` | RB-056–RB-058 | `false_precision_rejection`, `methodology_affirmation`, `uncertainty_credit` sub-scores; accuracy undefined |
| `time_sensitive` | RB-059–RB-060 | own label metrics + `valid_as_of` + Voyager 2026-11-18 milestone phase (`before`/`after` the run timestamp) |

Breakdowns: per-category and per-difficulty TRUE/FALSE/UNCERTAIN recall.

For Conditions A/B the raw answer is split into sentences with a fixed,
deterministic stance table (hedge cues → `UNCERTAIN`, negation cues →
`FALSE`, otherwise `TRUE`). This is deliberately conservative and fully
auditable; no model-based judgement is involved.

### Confidence intervals

`bootstrap_ci()` implements a **95% question-clustered bootstrap** with a
fixed seed (default `20260927`, default 2000 iterations): each iteration
resamples the scored *questions* with replacement — all claim rows of a
question, from every provider, move together — and recomputes the metric.
The same seed always reproduces identical intervals. Default metric paths:

```
factual_subclaims.macro.{precision,recall,f1}
factual_subclaims.{true,false}.{precision,recall}
false_premise.false_premise_recall
uncertainty_discipline.credit_rate
```

### Comparative analysis

`compare_conditions()` (also emitted automatically by the CLI when ≥ 2 runs
are scored) reports:

* A metrics, B metrics, C metrics (side by side),
* `C_minus_B` and `C_minus_A` — recursive arithmetic differences over
  numeric metric leaves.

No condition is ever labelled "best", "winner" or otherwise ranked; deltas
are descriptive arithmetic only.

## Tests

```bash
python -m pytest
```

60 harness tests (`test_claim_matcher.py`, `test_research_scorer.py`,
`test_research_harness.py`) use mocked providers and toy fixtures only; the
frozen benchmark is read-only in tests and its SHA-256 is asserted.

## What this harness does NOT do

* It does not modify `backend/`, `run_evaluation.py`, or any dataset file.
* It does not use an LLM as a judge, and scoring makes no network calls.
* It does not run the 60-question benchmark by itself — a real run requires
  an explicit `--condition` invocation without `--dry-run`.

