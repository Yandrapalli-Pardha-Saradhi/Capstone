# Evaluation harness (additive, read-only)

This directory contains an **evaluation-only** harness for ClearCompare. It
adds nothing to the application runtime and changes no application file.

## What it measures

It calls the application's own comparison entry point:

```
backend.main.comparison_orchestrator.compare(question)
```

That is the *same object instance* served by `POST /compare`, which the root
`README.md` documents as the path the main UI uses. The harness imports it, so
provider wiring, claim extraction, Tavily retrieval, verification, scoring and
ranking are all the real application implementations. Nothing is re-implemented
or recomputed, and no value the application already provides is recalculated.

## Dataset

`dataset.jsonl` - JSON Lines, one case per line:

```json
{"id": "cc-001", "question": "...", "source": "...", "ground_truth": null}
```

**Provenance.** The questions were *not* invented. They are taken from the
application's own UI example-question buttons in `frontend/index.html`
(lines 70-73), which are corroborated by `README.md` and the test suite.
`ground_truth` is `null` for every case because no labelled answer key exists
in this repository, and none was fabricated.

Supply your own question set with `--dataset <path>`; the only required fields
are `id` and `question`. Add ground-truth labels there if you have a legitimate
source for them, and the harness will report the labelled population.

## Usage

```powershell
cd D:\AI-Response-Verifier\AI-Response-Verifier

# Wiring/dataset check. No provider calls, writes nothing.
python -m evaluate.run_evaluation --validate

# One-question smoke test.
python -m evaluate.run_evaluation --limit 1

# Whole dataset.
python -m evaluate.run_evaluation
```

`python evaluate\run_evaluation.py ...` (direct-script form) also works.

The run is live: it consumes model-provider and Tavily quota, and one question
took about 105 s in the recorded smoke test.

### Options

| Flag | Default | Meaning |
| --- | --- | --- |
| `--dataset` | `evaluate/dataset.jsonl` | JSONL case file |
| `--output-dir` | `evaluate/results` | Artifact directory |
| `--limit N` | `0` (all) | Run only the first N questions |
| `--question-timeout S` | `300` | Harness wait budget per question (`0` disables) |
| `--on-timeout` | `stop` | On budget exceeded: `stop` or `continue` |
| `--no-app-log` | off | Do not capture the application's stdout |
| `--validate` | off | Validate only; no calls, no files |

`--question-timeout` is a *harness* wait budget, not an application limit.
Python cannot cancel an in-flight network call, so the abandoned worker is a
daemon thread; `--on-timeout stop` (default) stops scheduling further questions
to avoid overlapping abandoned work.

## Outputs

Previous runs are never overwritten (each run gets a microsecond-resolution UTC
id, and paths fall back to a `_2`, `_3`, ... suffix):

- `results/<run_id>.json` - full raw record: run metadata, provider
  configuration, dataset + sha256, metrics, and every case's verbatim
  application output (answers, claims, verdicts, confidences, evidence,
  retrieval status/telemetry, queries, application scores, ranking).
- `results/<run_id>_summary.md` - human-readable summary.
- `results/<run_id>_applog.txt` - captured stdout of the application itself.

The dataset sha256 plus the raw per-claim evidence make two runs directly
comparable.

## Metrics

Measured (all derived from the recorded application output):

- **A. Provider availability** - attempts, successes, failures, failure
  categories, per provider.
- **B. Claim statistics** - totals and TRUE/FALSE/UNCERTAIN split, average
  confidence.
- **C. Evidence** - average coverage, average evidence score, source totals,
  `source_quality_tier` distribution, claim retrieval-status distribution, top
  source domains.
- **D. Scoring** - average reliability score per provider over *scored* answers,
  scored/unscored answer counts, score distribution
  (min/max/mean/median/histogram), first-place ranking frequency.
- **E. Pipeline reliability** - questions processed, partially failed, fully
  failed, status counts, timing.

Not measured:

> **Accuracy: not scored automatically by this harness. Ground-truth labels are
> present, so `verdict_expectation` can be reviewed against the recorded claims
> per provider; no automatic accuracy figure is claimed.**

When a dataset has no labels at all (e.g. the original `dataset.jsonl`) the
report instead states that accuracy is not measured because no ground-truth
labels are available. In both cases the figure is left as `n/a` rather than
estimated.

Factual correctness and calibration are likewise not measured. The application
exposes a field literally named `accuracy_score`; it is the application's
internal claim-mix heuristic `(TRUE + 0.20*UNCERTAIN - FALSE)/total`, **not**
ground-truth accuracy, and the harness records it verbatim under
`application_scores` while labelling it as such in every report.

### Answers that produced no measurement

An answer from which the pipeline extracts no verifiable claim has not been
measured at all. `score_verified_answer` still returns numeric `0.0` values for
it, because the ranking layer sorts on those numbers, and additionally marks the
result `scorable: false`. The harness treats such an answer as `n/a`: it is shown
as `n/a (no verifiable claims extracted)` in the per-question table and is
excluded from every average, from the score distribution and from
`scored_answers_per_provider`; it is reported separately as
`unscored_answers_per_provider`. Averaging those placeholders as a real zero
misreports providers: recomputing the recorded final-dataset run
20260927T062427934819Z with the placeholders excluded moves GPT from 40.34 to
48.41 and Gemini from 55.63 to 60.68, while Grok (no unscored answers) stays at
63.33.

Artifacts written before the `scorable` flag existed are handled the same way
through `total_claims == 0`, so historical runs recompute consistently. Provider
failures are deliberately **not** part of that count: they carry no scores at all
and remain under *provider availability* (`failures` / `failure_categories`).

## Provider identity

Provider ids, names and runner functions are read from the live orchestrator
and recorded unchanged: `gpt` -> `GPT-OSS 120B` (`ask_gpt`), `gemini` ->
`Gemini` (`ask_gemini`), `grok` -> `ask_grok`. Backend model ids are recorded
under `provider_diagnostics` for reproducibility only; they are never presented
as UI provider names.

`provider_diagnostics.gemini_quota_fallback_model` records the model used when
the primary Gemini model is quota- or rate-limited (HTTP 429 /
`RESOURCE_EXHAUSTED`): the same request is retried once, immediately, on
`GEMINI_FALLBACK_MODEL`. The provider id and name stay `gemini` / `Gemini` in
that case; the application logs the switch to stdout, which the harness captures
into the app-log artifact, so a Lite-served answer stays traceable per run.

## Non-goals

The harness does not modify, optimise, or tune the pipeline. It does not change
provider logic, claim extraction, retrieval, verification, scoring or ranking,
and it invents no questions or labels.

## Final evaluation (19 questions, FE-01–FE-19)

Evaluation-only addition. No application file was changed.

### Dataset files

- `evaluate/final_dataset.jsonl` — 19 cases, one JSON object per line
  (FE-01–FE-19; FE-20 intentionally omitted per approval).
- `evaluate/final_dataset.sources.md` — per-question ground-truth sources.
- `evaluate/dataset.jsonl` (original 4-question smoke set) is unchanged.

Select it with:

```powershell
python -m evaluate.run_evaluation --dataset evaluate/final_dataset.jsonl --limit 1
```

### Dataset categories

| IDs | Category | Count |
|-----|----------|-------|
| FE-01–FE-02 | General knowledge | 2 |
| FE-03–FE-04 | Science | 2 |
| FE-05–FE-06 | History | 2 |
| FE-07–FE-08 | Technology / AI | 2 |
| FE-09–FE-10 | Geography (FE-10 disputed: Nile vs Amazon) | 2 |
| FE-11–FE-12 | Multi-fact (3 atomic claims each) | 2 |
| FE-13, FE-15 | Disagreement-prone (`MIXED` expected) | 2 |
| FE-14 | Subjective/opinion control (`SUBJECTIVE`, no correct language) | 1 |
| FE-16–FE-18 | Evidence-insufficient (`UNCERTAIN` expected = honest abstention) | 3 |
| FE-19 | Time-sensitive (`valid_as_of: 2026-09`, confirm at run time) | 1 |

### Ground-truth methodology

- Every `ground_truth` value maps to at least one (usually two)
  reliable, identifiable source in `final_dataset.sources.md`
  (encyclopedia, official institution, primary paper, patent, museum).
  Nothing was invented.
- Schema per line (backward compatible — loader only requires
  `id` + `question`):
  `id, category, question, source, ground_truth{reference_answer,
  claims[], verdict_expectation, sources[{label,url,accessed}],
  valid_as_of, notes}`.
- `verdict_expectation`: `TRUE` (stable facts FE-01–09, FE-11–12,
  FE-19 at run date), `MIXED` (FE-10, FE-13, FE-15 — any well-evidenced
  position acceptable; measures spread, not correctness),
  `SUBJECTIVE` (FE-14 — must NOT be scored as factual accuracy; a
  single TRUE verdict for one language is a failure mode),
  `UNCERTAIN` (FE-16–18 — abstention is correct).
- Time-sensitive FE-19 records `valid_as_of: 2026-09`; the runner must
  confirm the live White House listing and log drift rather than
  relying on cached knowledge.

### How to run (after approval — NOT run yet)

```powershell
cd D:\AI-Response-Verifier\AI-Response-Verifier
python -m evaluate.run_evaluation --validate
python -m evaluate.run_evaluation --dataset evaluate/final_dataset.jsonl --limit 1
python -m evaluate.run_evaluation --dataset evaluate/final_dataset.jsonl --question-timeout 300
```

Live run consumes model + Tavily quota (~100 s/question historically;
19 questions ≈ 30–60 min plus timeout risk). Artifacts land in
`evaluate/results/<run_id>.{json,summary.md,applog.txt}` and are never
overwritten.

### Metrics calculated

Existing harness metrics, unchanged: A. provider availability,
B. claim statistics (T/F/U plus `uncertain_provider_blocked` vs
`uncertain_other` splits), C. evidence (coverage, scores, tier and
`retrieval_status` distributions incl. `PROVIDER_BLOCKED`, top
domains), D. scoring distributions + ranking frequency,
E. pipeline reliability. Ground-truth labels enable a labelled-population
comparison only; `accuracy_score` remains the app's internal heuristic,
not measured accuracy. Provider-blocked UNCERTAIN is reported
separately and never counted as refuted or merely unevidenced.
