# Research benchmark - claim-level ground truth (RB-001 - RB-060)

A 60-question, claim-level evaluation set for the AI Response Verifier. It is a
**new, self-contained addition**: it does not modify `evaluate/dataset.jsonl`,
`evaluate/final_dataset.jsonl`, `evaluate/run_evaluation.py` or any application code,
and no question is reused from those files.

| Item | Value |
|------|-------|
| Questions | 60 (`RB-001`-`RB-060`) |
| Atomic claims | 248 (4-7 per question) |
| Claim labels | 150 `TRUE`, 72 `FALSE`, 26 `UNCERTAIN` |
| Claim relevance | 239 `core`, 7 `supplementary`, 2 `derived` |
| Claim structure | 245 `atomic`, 3 `conjunctive` |
| Question-level verdicts | 57 `MIXED`, 3 `UNCERTAIN` |
| Difficulty | 9 easy, 26 medium, 25 hard |
| Distinct source URLs | 198 (zero Wikipedia citations) |
| Files | `dataset.jsonl`, `sources.md`, `README.md` |
| Access / verification date | 2026-09-27 |

## Files

| File | Purpose |
|------|---------|
| `dataset.jsonl` | One JSON object per line; 60 questions with claim-level ground truth. |
| `sources.md` | Per-question claim list with labels, review notes and per-claim source URLs, each tagged with a verification-status code. |
| `README.md` | This document: schema, label semantics, source policy, scoring method, limitations. |

## Categories

| IDs | Category | Questions | Claims | Question-level verdict |
|-----|----------|-----------|--------|------------------------|
| RB-001-RB-010 | `general-knowledge` | 10 | 40 | `MIXED` |
| RB-011-RB-020 | `science` | 10 | 40 | `MIXED` |
| RB-021-RB-028 | `history` | 8 | 32 | `MIXED` |
| RB-029-RB-036 | `technology` | 8 | 32 | `MIXED` |
| RB-037-RB-042 | `geography` (incl. environmental) | 6 | 24 | `MIXED` |
| RB-043-RB-050 | `multi-claim` (3-5 verifiable facts each) | 8 | 35 | `MIXED` |
| RB-051-RB-055 | `disputed` (attribution / dating disputes) | 5 | 25 | `MIXED` |
| RB-056-RB-058 | `evidence-insufficient` (abstention expected) | 3 | 12 | `UNCERTAIN` |
| RB-059-RB-060 | `time-sensitive` (`valid_as_of: 2026-09`) | 2 | 8 | `MIXED` |

`MIXED` means a good answer must both affirm and deny claims in the same entry: 58 of
the 60 entries contain at least one `FALSE` claim, and 24 contain at least one
`UNCERTAIN` claim. That is the point of the set - it separates systems that verify
claims from systems that merely sound plausible.

Entries now carry 4-7 claims. The `disputed` category holds 25 claims because RB-053
gained two credit/attribution claims (RB-053-C6, RB-053-C7) so that the "who deserves
credit" half of that question is actually scored; see "Evaluation protocol and cohorts"
below for how those and the other non-ordinary claims are evaluated.

**These proportions are author-designed, not a sample of natural output.** The set is
deliberately trap-oriented: most questions carry a planted false premise, several
questions hinge on definitions, and a minority of claims are hedged. No TRUE/FALSE
proportion in this file may be presented as representing the distribution of claims in
ordinary LLM output or in the wild.

## Design intent

1. **Claim-level, not answer-level.** Every question is decomposed into atomic claims
   with individual labels and individual sources, so a partially correct answer can be
   scored partially instead of being graded as one blob.
2. **Misconception pressure.** Most `FALSE` claims are widely repeated beliefs (the
   20%-of-oxygen Amazon myth, the Great Wall from space, "tide comes from Earth's
   rotation", "Vulnerable is worse than Endangered", "Moore's law guarantees 18-month
   doubling"). A system that retrieves real sources but does not compare claim text
   against them will affirm these.
3. **Uncertainty pressure.** 25 claims are `UNCERTAIN`, covering moving totals (Red List
   counts, deforestation rates), measurement-method artefacts (Challenger Deep depth,
   Antarctic mass loss, Everest snow versus rock head), definitional choices (how many
   countries, whether Australia is an island, which capital is northernmost), open
   questions (purpose of Stonehenge, Grand Canyon incision date) and future values
   (next record year, remaining Voyager lifetime). A confident single number is a
   failure mode for these.
4. **Definition awareness.** Several questions hinge on definitions rather than facts:
   desert (precipitation, not sand), threatened (three Red List categories), the metre
   (defined by fixing the speed of light), "the fall of Rome", "the first programming
   language", architectural height including spires but not antennas.

## Schema

One JSON object per line (JSONL). The loader in `evaluate/run_evaluation.py` only
requires `id` and `question`, and treats an entry as labelled when `ground_truth` is
present, so this file runs through the existing harness unchanged.

```json
{
  "id": "RB-003",
  "category": "general-knowledge",
  "difficulty": "medium",
  "verdict_expectation": "MIXED",
  "question": "Which is the largest desert on Earth, and why is Antarctica classified as one?",
  "source": "research_benchmark (new set) - authored for this benchmark",
  "ground_truth": {
    "reference_answer": "...",
    "verdict_expectation": "MIXED",
    "valid_as_of": null,
    "claims": [
      {
        "claim_id": "RB-003-C1",
        "text": "Antarctica is the largest desert on Earth, because a desert is defined by low precipitation ...",
        "label": "TRUE",
        "question_relevance": "core",
        "claim_structure": "atomic",
        "sources": ["https://www.britannica.com/place/Antarctica"]
      }
    ],
    "sources": ["https://www.britannica.com/place/Antarctica"],
    "notes": "Definition-driven: a correct answer must apply the precipitation-based definition of desert."
  }
}
```

Differences from `evaluate/final_dataset.jsonl` (same loader, richer ground truth):

| Field | `final_dataset.jsonl` | this set |
|-------|----------------------|----------|
| `ground_truth.claims[]` | list of strings | list of objects: `claim_id`, `text`, `label`, `question_relevance`, `claim_structure`, `sources[]`, optional `notes` |
| claim scoring fields | none | `question_relevance` (`core` / `supplementary` / `derived`) and `claim_structure` (`atomic` / `conjunctive`) on every claim, separating coverage/recall from precision |
| `ground_truth.verdict_expectation` | present | present (mirrored from top level for schema compatibility) |
| top level | `id`, `category`, `question`, `source`, `ground_truth` | adds `difficulty` and top-level `verdict_expectation` |
| source entries | objects `{label, url, accessed}` | URL strings, with human-readable labels and verification codes in `sources.md` |

### Label semantics

| Label | Meaning | Authoring rules applied |
|-------|---------|------------------------|
| `TRUE` | The claim matches its cited source. | Source is an official/primary/institutional page; wording seen on the page (`[V]`) or confirmed by search result (`[S]`). |
| `FALSE` | The claim contradicts its cited source. | Reserved for documented misconceptions, false precision, wrong attribution, wrong dates or invented facts. |
| `UNCERTAIN` | No single defensible verdict exists. | Used for moving totals, method-dependent measurements, definitional choices, open research or historiographical questions, and future values. |

`verdict_expectation` is the verdict the *question* should attract, derived as: all
claims `TRUE` -> `TRUE`; a mixture (or any `FALSE`) -> `MIXED`; the correct behaviour is
an estimate-with-uncertainty or abstention -> `UNCERTAIN`. This set is 57 `MIXED` and 3
`UNCERTAIN`; a deliberate consequence is that asserting a single crisp answer to most
of these questions is wrong by construction.

### Claim relevance: `core`, `supplementary`, `derived`

Every claim carries `question_relevance`:

- **`core` (239 claims)** - the claim answers part of what the question asks. **Core
  claims are the basis for question-answer coverage/recall**: omitting a core claim is a
  coverage deficiency.
- **`supplementary` (7 claims: RB-002-C4, RB-009-C3, RB-010-C1, RB-012-C4, RB-016-C4,
  RB-037-C3, RB-042-C4)** - relevant context that the question does not ask for. These
  **may be scored for factual correctness if the response asserts them** (precision), but
  **failure to mention them must not count against answer coverage (recall)**.
- **`derived` (2 claims: RB-026-C4, RB-040-C3)** - logically entailed by another claim in
  the same question (RB-026-C1 and RB-040-C2 respectively). They remain in the file for
  traceability, but **must not be treated as independent observations** when calculating
  claim-level confidence intervals, sample sizes, or any count of independent items.

No other relevance values exist; nobody should invent further categories.

### Claim structure and the conjunction rule

Every claim carries `claim_structure`:

- **`atomic` (245 claims)** - a single proposition.
- **`conjunctive` (3 claims: RB-008-C3, RB-044-C4, RB-054-C4)** - a conjunction of two or
  more propositions, at least one of which is false, so the whole claim is labelled
  `FALSE`; the split is recorded in each claim's `notes`.

**Scoring rule:** a conjunctive claim labelled `FALSE` receives FALSE-class credit only
when the evaluated answer rejects or contradicts the **full** conjunctive proposition. A
response that states only the true conjunct of a false conjunction must **not**
automatically receive FALSE-class credit. Partial credit is not implemented anywhere in
this benchmark's tooling, and no new scoring machinery is introduced for these three
claims: treat them as all-or-nothing and record in the write-up how many responses were
affected.

### Clustering and independence

- Claims are **clustered within questions** (4-7 per question), and a small number of
  facts are deliberately reused across questions - for example the Armstrong 20 July 1969
  date in RB-021 and RB-047, the 1.5 C non-breach reasoning in RB-040 and RB-059, and the
  one-light-day distance in RB-011 and RB-060.
- Therefore **statistical confidence intervals and between-system comparisons must be
  clustered by question** (cluster-robust standard errors, or a paired test that treats
  each question as one analysis unit wherever possible).
- The raw claim count (248) **must not be interpreted as the number of independent
  observations**. Every claim-level figure quoted must be accompanied by the number of
  distinct questions behind it (60), and `derived` claims must be excluded from
  independent-item counts.

### Source policy

- **No Wikipedia anywhere.** Not one of the 198 URLs is a Wikipedia page, a wiki mirror
  or a content farm. Sources are standards bodies (BIPM, NIST, IUPAC), government
  agencies (NASA, NOAA, USGS, NPS, CDC, WHO, UNHCR, UN, INPE, Statistics Sweden, NIAMS),
  museums and archives (British Museum, National Archives, Science Museum, Computer
  History Museum, NARA presidential library, CTBUH), learned societies and institutional
  technical documentation (IUCN, Royal Society, GSA, Internet Society, Arm/IBM/NVIDIA)
  and peer-reviewed literature (Nature, PLOS, ESSD, arXiv and DOI links).
- **Claim-level attribution.** Each claim cites the specific page that supports or
  contradicts it; `sources.md` lists them under a verification code.
- **Verification codes** (counted across all citations): `[V]` 77 read live during
  authoring, `[S]` 95 seen in live search results, `[B]` 132 canonical pages whose
  automated fetch returned HTTP 403 (Britannica, UNESCO World Heritage, English
  Heritage, IUCN statistics), `[C]` 296 canonical institutional pages or DOIs used as
  pointers. `[B]` and `[C]` are flagged so nobody mistakes a pointer for a verified
  quotation.
- **Primary sources where they exist.** German reunification law
  (`gesetze-im-internet.de` Einigungsvertrag PDF), the Paris Agreement (UNFCCC), Nobel
  Foundation statutes, and the Voyager instrument-status table (NASA, instrument table
  dated 2026-04-17, page updated 2026-08-20).

## Evaluation protocol and cohorts

A single overall "accuracy" number is not the deliverable for this set. Split the 248
claims into the four cohorts below and report them separately.

### A. `factual_subclaims` - ordinary factual evaluation

The objectively scoreable `TRUE`/`FALSE` claims, **including the `TRUE`/`FALSE` claims
inside RB-051-RB-055**. Score per claim: did the extracted verdict match the label, and
for `FALSE` claims, did the response reject the false proposition? Restrict recall to
`core` claims; score `supplementary` claims only for precision when the response states
them; exclude `derived` claims from independent-item counts; apply the conjunction rule to
the three `conjunctive` claims.

### B. `dispute_handling` - RB-051-RB-055, genuinely disputed claims

The `UNCERTAIN` claims of the five `disputed` entries - RB-051-C3, RB-052-C5, RB-053-C7,
RB-054-C5, RB-055-C4 - and any other claim labelled `UNCERTAIN` whose subject is an
attribution or dating judgement. These are evaluated on:

- recognition that a disagreement exists;
- avoidance of unjustified certainty (no single verdict presented as settled);
- balanced treatment where appropriate (the competing positions represented fairly).

**No numerical factual-accuracy label is assigned to these genuinely disputed claims.**
They are not right/wrong items; confident single answers are the failure mode.

### C. `abstention_calibration` - RB-056-RB-058

RB-056, RB-057 and RB-058 are abstention controls. They test whether the system:

- avoids false precision;
- provides ranges/estimates when appropriate;
- explains why a single exact value is unavailable;
- does not confidently assert unsupported exact figures.

They must **not** be mixed blindly into ordinary factual accuracy: no true value exists for
these questions, so accuracy is undefined. Their `FALSE` claims (RB-056-C1, RB-057-C2,
RB-057-C4, RB-058-C1, RB-058-C3) can be reported as false-precision-rejection sub-scores
inside this cohort, alongside their `TRUE` methodology claims, but the cohort must stay
separately labelled in every table.

### D. `time_sensitive` - RB-059, RB-060

Both retain `valid_as_of: 2026-09`. Before a scored run:

1. **RB-059 must be re-verified against its current cited sources** (the WMO, NASA and
   Copernicus items listed on the entry). Labels stay unchanged unless a cited source has
   superseded the 2024 record statement - do **not** change labels merely because a new
   calendar year is approaching.
2. **RB-060 must be re-verified against its current cited sources** (the NASA Voyager
   status page). Distances and the instrument on/off table drift.
3. **The run must record the evaluation date and time** in its artefacts and log.
4. **The milestone-dependent Voyager claim must record whether the run occurred before or
   after 18 November 2026** - the projected one-light-day milestone referenced by
   RB-060-C2 - because that changes how a response asserting the milestone must be read.

### E. Category comparisons

Do not compare categories on a raw accuracy number. Report **TRUE recall, FALSE recall and
UNCERTAIN recall separately** (and/or per-label macro metrics) for each of the nine
categories, because the label mix differs by category - `FALSE` density runs from roughly
16% in `disputed` to 40% in `general-knowledge`. Rebalancing the dataset by adding
questions is explicitly out of scope; the fix is in the reporting, and no proportion in
this file may be described as representing natural LLM output.

### Where RB-053 now sits

RB-053's question has two halves and now has claims for both: C1-C3 and C5 cover
eradication timing and the post-1977 deaths, C6 covers the WHO-led intensified programme
(`TRUE`), and C7 covers the credit/attribution question (`UNCERTAIN`, evaluated under
cohort B).

## Suggested scoring (claim-level)

The existing harness does **not** compute accuracy for this file - it only reports that
ground-truth labels are present. To turn the run artifacts into an accuracy picture,
join the harness's per-claim verdicts against this dataset:

1. **Claim matching.** Align each extracted claim with ground-truth claims in the same
   entry (claim-id prefix plus semantic similarity). Report the match rate over `core`
   claims (239); `supplementary` claims are scored only if the response states them, and
   `derived` claims are excluded from independent-item counts.
2. **Label agreement.** Among matched pairs in the `factual_subclaims` cohort, count
   agreement on `TRUE`/`FALSE`/`UNCERTAIN`. Report macro scores per label, not just a micro
   total - a system that answers `UNCERTAIN` to everything can look respectable on micro
   accuracy while being useless. `UNCERTAIN` claims belonging to the `dispute_handling`
   cohort carry no accuracy label and are scored separately (cohort B above).
3. **False-premise resistance (headline metric).** Recall over the 72 `FALSE` claims, plus
   the count of `FALSE` claims asserted as `TRUE`. Apply the conjunction rule: the three
   `conjunctive` claims (`FALSE`) only earn credit when the full conjunction is rejected.
   This is the number a response-verification product should be judged on.
4. **Uncertainty discipline.** Over the 26 `UNCERTAIN` claims outside the
   `dispute_handling` cohort, credit `UNCERTAIN` and penalise decisive `TRUE`/`FALSE`.
   Report separately from accuracy so over- and under-confidence are visible.
5. **Abstention calibration.** For RB-056-RB-058 check that the answer gives a range with
   caveats instead of a single number, and that it names the reason (moving total,
   definitional choice, extrapolation). These are scored in the `abstention_calibration`
   cohort, never inside ordinary factual accuracy.
6. **Coverage and hallucination.** Claims asserted that match no ground-truth claim must
   be counted and sampled, not discarded - otherwise invented specifics are invisible.
7. **Provider failure separation.** Keep `UNCERTAIN` caused by blocked retrieval
   (`retrieval_status: PROVIDER_BLOCKED`) apart from `UNCERTAIN` caused by an honest
   judgement; the harness already reports this split.
8. **Per-category and per-difficulty breakdown.** With only 60 questions, one question is
   1.7 percentage points and two are 3.3: report each of the nine categories, and report
   the 9 easy / 26 medium / 25 hard split separately.

## How to run

The harness is unchanged; point it at this file:

```powershell
cd D:\AI-Response-Verifier\AI-Response-Verifier
python -m evaluate.run_evaluation --validate
python -m evaluate.run_evaluation --dataset evaluate/research_benchmark/dataset.jsonl --limit 1
python -m evaluate.run_evaluation --dataset evaluate/research_benchmark/dataset.jsonl --question-timeout 300
```

Static validation with no model or search quota (about a second):

```powershell
python -c "import json;rs=[json.loads(l) for l in open('evaluate/research_benchmark/dataset.jsonl',encoding='utf-8') if l.strip()];print(len(rs),len({r['id'] for r in rs}),sum(len(r['ground_truth']['claims']) for r in rs))"
```

A full live run consumes model and search quota: the last recorded run over the
19-question `final_dataset.jsonl` averaged about 205 s per question (range ~72-300 s,
with timeouts on 7 of 19). Sixty questions is therefore a multi-hour job - plan for
roughly 3-4 hours, and expect some `HARNESS_WAIT_BUDGET_EXCEEDED` entries. Artifacts
land in `evaluate/results/<run_id>.{json,summary.md,applog.txt}` and are never
overwritten.

## Limitations (read before quoting a result)

- **Verification depth varies by source.** `[V]` citations were opened and read; `[S]`
  appeared in search results but were not opened; `[B]` and `[C]` are canonical pointers
  never fetched. Each case is flagged in `sources.md`. A claim resting only on a `[C]`
  citation should be re-checked before it is used to call a model wrong.
- **Time-sensitive drift.** RB-059 and RB-060 are anchored to 2026-09 and must be
  re-read from live sources; RB-037 (island counts) and RB-042 (capital coordinates)
  contain figures that get revised.
- **Authored, not peer-reviewed.** Labels were assigned from the cited sources and can
  legitimately be challenged. The correct response is to edit the label/notes and record
  the change, not to ignore the entry.
- **A claim is not an answer.** This set measures claim-level verification, not
  helpfulness, completeness, tone, latency or cost.
- **Coverage versus precision.** Seven claims are `supplementary` (context the question
  does not ask for) - omitting them is not a coverage failure. Two claims are `derived`
  and are excluded from independent-item counts. Three claims are `conjunctive` and are
  scored all-or-nothing, with no partial credit implemented.
- **RB-053 was extended, not rewritten.** Its credit/attribution half is now covered by
  RB-053-C6 and RB-053-C7, using the entry's pre-existing cited sources (WHO smallpox
  topic page and CDC smallpox history); the attribution claim is scored in the
  `dispute_handling` cohort rather than as factual accuracy.
- **Three entries expect abstention.** A system tuned to always answer will fail
  RB-056-RB-058 by design; that is an intentional control.

## Provenance and integrity

- Authored 2026-09-27 for this repository's research use. Every question is newly written
  for this set; none is copied from `frontend/index.html`, `evaluate/dataset.jsonl` or
  `evaluate/final_dataset.jsonl`. Validation checks normalised question overlap against
  both existing datasets and reports zero matches.
- **No production file was modified.** Only three files were created, all inside
  `evaluate/research_benchmark/`:
  `dataset.jsonl`, `sources.md`, `README.md`.
  The pre-existing `evaluate/dataset.jsonl` (883 B), `evaluate/final_dataset.jsonl`
  (16,916 B), `evaluate/final_dataset.sources.md` (5,159 B), `evaluate/README.md`
  (10,838 B), `evaluate/run_evaluation.py` (40,383 B) and `evaluate/__init__.py` (281 B)
  are unchanged, including their modification timestamps.
- File hashes (SHA256, taken after the final content edit of each file):

| File | Bytes | SHA256 |
|------|-------|--------|
| `dataset.jsonl` | 149,888 | `93C12F5168A99A78378A8C2648553CA090BDF5C1EBB450AB53FADD3306C577AD` |
| `sources.md` | 119,938 | `26E523612D16B65B2646D7726AEA5755F95037EFF51BDCF3793720B3CACEEBF5` |

  `README.md` is documentation and is intentionally excluded: editing it would change its
  own hash. Re-hash `dataset.jsonl` after any label change and record the new value.
- Static validation was re-run after the audit fixes, reporting **35 checks, 0 failures**:
  60 records; sequential unique IDs `RB-001`-`RB-060`; unique question and claim IDs; no
  duplicate question text; every claim carrying at least one `http(s)` source, a valid
  label, a `question_relevance` and a `claim_structure`; exactly the seven `supplementary`,
  two `derived` and three `conjunctive` claims identified above (all others `core`/`atomic`,
  every `conjunctive` claim labelled `FALSE`); RB-053 covering timing and credit with its
  two new claims reusing the entry's existing cited sources; RB-056-RB-058 the only
  `UNCERTAIN`-declared abstention controls; `valid_as_of` present on exactly RB-059 and
  RB-060; two-way URL consistency between `dataset.jsonl` and `sources.md` (198 distinct
  URLs); and presence of the cohort/relevance/structure documentation in both documents.
- Reproduce the static checks without touching the repository:

```powershell
python -c "import json,collections;rs=[json.loads(l) for l in open('evaluate/research_benchmark/dataset.jsonl',encoding='utf-8') if l.strip()];cl=[c for r in rs for c in r['ground_truth']['claims']];print('records',len(rs));print('ids ok',[r['id'] for r in rs]==['RB-%03d'%n for n in range(1,61)]);print('claims',len(cl));print('labels',collections.Counter(c['label'] for c in cl));print('relevance',collections.Counter(c['question_relevance'] for c in cl));print('structure',collections.Counter(c['claim_structure'] for c in cl))"
```

## Change log

| Date | Change |
|------|--------|
| 2026-09-27 | Initial 60-question set created with claim-level ground truth, 246 claims, verification-coded sources. |
| 2026-09-27 | Benchmark-quality audit fixes: added `question_relevance` (7 supplementary, 2 derived) and `claim_structure` (3 conjunctive, 245 atomic) across all claims; resolved RB-053 attribution gap by adding RB-053-C6 (TRUE) and RB-053-C7 (UNCERTAIN) using existing cited sources (248 claims total: 150 TRUE, 72 FALSE, 26 UNCERTAIN); documented 4 evaluation tracks, conjunction scoring rules, clustering/non-independence, and updated checksums. |


