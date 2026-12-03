# AI Response Verification System

**A multi-LLM framework for automated fact verification and credibility assessment.**

The project sends the same question to configured language-model providers, checks factual claims in their responses against retrieved web evidence, and presents claim-level findings and a deterministic comparison in a browser UI.

## Problem statement

Language models can produce fluent answers containing unsupported or incorrect factual statements. Comparing answers by style or length does not establish whether their claims are grounded. This project makes the verification process more inspectable by extracting claims, retrieving evidence, classifying evidence in relation to each claim, and exposing the resulting scores and sources.

## Objectives

- Compare answers generated for the same question by multiple configured providers.
- Extract factual claims from each response while avoiding adding facts that the response did not state.
- Retrieve and assess web evidence for each claim.
- Preserve `TRUE`, `FALSE`, and `UNCERTAIN` outcomes and show evidence coverage and sources.
- Rank answers using deterministic scoring rather than a second LLM as judge.

## Key features

- FastAPI service with `/compare`, `/verify`, `/ask`, `/providers`, and `/health` endpoints.
- Static HTML, CSS, and JavaScript frontend for asking a question and inspecting the comparison.
- GPT-OSS through Groq, Gemini through Google GenAI, and a Grok-labelled provider slot backed by OpenRouter when configured or xAI otherwise.
- Gemini claim extraction when configured, with a conservative local extraction fallback.
- Tavily web search, evidence retrieval, source quality metadata, and a legacy public-search fallback.
- Claim verdicts, evidence and coverage metrics, provider error isolation, and deterministic answer ranking.
- Evaluation tools and unit tests. Local datasets, indexes, and generated evaluation runs are not required for the web app.

## Repository layout

```text
backend/                 FastAPI app, model clients, retrieval and verification
  model_comparison/      Multi-model orchestration and ranking
  verification/          Claim extraction and response verification
frontend/                Static browser interface (HTML, CSS, JavaScript)
data/                    Data preparation, retrieval and evaluation scripts
evaluate/                Evaluation runner, scorer, benchmark and documentation
tests/                   Unit tests
requirements.txt         Python runtime dependencies
.env.example             Credential-free configuration template
```

Downloaded corpora, processed data, embeddings, local indexes, caches, logs, and evaluation run artifacts are excluded from Git by `.gitignore`. Use the scripts in `data/` to prepare optional local research data; the live web verification path uses the configured web search provider.

## Architecture and workflow

```text
Browser → POST /compare → model orchestrator → configured LLM providers
                                  ↓
                    claim extraction for each answer
                                  ↓
                 targeted evidence search and retrieval
                                  ↓
               evidence classification and claim verdicts
                                  ↓
                  deterministic scores and model ranking
                                  ↓
                      comparison shown in the UI
```

The frontend is a static page and calls `http://127.0.0.1:8000` directly. FastAPI currently enables cross-origin requests for browser access. Provider calls and verification can take time and depend on external services.

## Multi-LLM verification process

1. The comparison endpoint receives one question and passes it to each configured provider runner.
2. Provider failures are isolated so an unavailable model does not prevent successful providers from being compared.
3. Each generated answer is independently passed to the response verifier.
4. Claims are extracted with Gemini when its client is configured. If it is unavailable or does not return usable claims, a conservative deterministic fallback extracts candidate factual sentences from the supplied response.
5. The verifier creates targeted searches for claims, retrieves evidence, and retains source metadata and retrieval status.
6. Evidence is classified relative to the claim as `SUPPORTS`, `CONTRADICTS`, `CONTEXT`, or `IRRELEVANT`. Claim verdicts are aggregated as `TRUE`, `FALSE`, or `UNCERTAIN`.
7. The comparison orchestrator computes claim-mix, evidence, and confidence scores, then ranks scorable answers. A result with no extracted claims is marked unscorable; numeric placeholders are not a measured zero-quality result.

## Claim extraction and evidence classification

The Gemini extraction prompt asks for claims explicitly stated in the response and prohibits adding facts from background knowledge. Atomic splitting is allowed when it preserves the stated content. If Gemini is not configured or returns no usable claims, the fallback operates on the response text itself; extraction quality can therefore vary with the answer and provider.

Evidence classification uses deterministic claim and evidence relationship logic in `backend/web_retrieval.py`, including source metadata and retrieved text. Page-level co-occurrence alone is not sufficient for a support or contradiction label. Relevant material that does not establish either relation can remain contextual; weak or unrelated material does not become a verified fact. The project does not use an LLM as the final credibility judge.

## Credibility and evidence coverage scoring

The `/compare` ranking score is computed per answer from extracted claim verdicts:

- Claim-mix score: `(TRUE + 0.20 × UNCERTAIN − FALSE) / total × 100`, clamped to 0–100.
- Evidence score: response evidence coverage, expressed as a percentage.
- Confidence score: mean claim confidence, expressed as a percentage.
- Overall score: `0.60 × claim-mix + 0.25 × evidence + 0.15 × confidence − 35 × FALSE-claim fraction`, clamped to 0–100.

Coverage measures how many claims have evidence and is not itself proof of truth. `UNCERTAIN` claims receive limited partial credit rather than being treated as false. When there are no extracted claims the result is marked unscorable. These are application heuristics, not a calibrated probability or a ground-truth accuracy measurement.

The single-response verification path also exposes the existing response-level credibility metrics from `backend/response_scoring.py` and `backend/web_retrieval.py`; these are separate from the comparison ranking fields.

## Technology stack

- Python, FastAPI, Uvicorn, Pydantic, and `python-dotenv`
- OpenAI-compatible SDK for Groq, OpenRouter, and xAI endpoints
- Google GenAI SDK for Gemini
- Requests and Tavily's search API for web evidence retrieval
- Plain HTML, CSS, and JavaScript frontend
- `unittest`-style tests under `tests/` and evaluation scripts under `evaluate/`

## Installation

Python 3.10 or newer is recommended. From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and add the credentials for the services you intend to use. At minimum, set `TAVILY_API_KEY` for the primary web evidence provider. Configure one or more LLM providers to generate answers. Missing provider credentials are reported as unavailable; verification can use the existing legacy web-search fallback if Tavily is unavailable, but provider and evidence behavior depends on external service availability.

### Provider configuration

| Provider | Environment variables | Behavior |
|---|---|---|
| GPT-OSS | `GROQ_API_KEY`, optional `GROQ_BASE_URL`, `GROQ_MODEL` | Groq OpenAI-compatible endpoint; model defaults to `openai/gpt-oss-120b`. |
| Gemini | `GEMINI_API_KEY`, optional `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL` | Google GenAI; also used for claim extraction. |
| Grok-labelled slot | `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` or `GROK_API_KEY` / legacy `XAI_API_KEY` | OpenRouter is preferred when configured; otherwise xAI is used. |
| Web evidence | `TAVILY_API_KEY` | Tavily search. Search depth defaults to `basic`. |

Gemini quota/rate-limit fallback and transient retry settings are shown in `.env.example`. Keep credentials only in your local `.env`; do not commit it.

## Run the application

Start the API from the repository root:

```powershell
python -m uvicorn backend.main:app --reload
```

Open `frontend/index.html` in a browser. The interface calls the local API at `http://127.0.0.1:8000`.

Check service and provider readiness:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/providers
```

## API examples

Compare configured models:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/compare `
  -ContentType 'application/json' `
  -Body '{"question":"Who invented the telephone?"}'
```

Verify an existing response:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/verify `
  -ContentType 'application/json' `
  -Body '{"response":"Alexander Graham Bell was born in Scotland."}'
```

`POST /ask` remains available for the legacy multi-model response schema. See the FastAPI interactive API documentation at `http://127.0.0.1:8000/docs` while the server is running.

## Tests and evaluation

Run the unit tests with:

```powershell
python -m unittest discover -s tests -v
```

The evaluation runner and research harness are documented in `evaluate/README.md` and `evaluate/RESEARCH_HARNESS.md`. Some evaluation modes make live LLM and web-search requests and can consume provider quota; consult those docs before running them. The local research datasets, model outputs, and evidence indexes are intentionally not tracked in this repository.

The default `requirements.txt` covers the API and live verification flow. The separate legacy/local corpus utilities under `data/` and `backend/retrieval.py` additionally use `numpy`, `faiss-cpu`, `sentence-transformers`, `scikit-learn`, and/or `transformers`; those optional machine-learning packages are not installed by the standard web-app setup.

## Limitations

- Model generation, claim extraction, and web search depend on third-party availability, quotas, latency, and configuration.
- Search results can be incomplete, stale, or biased; retrieved content and deterministic relation rules can misclassify evidence.
- Claim extraction can omit claims, split them imperfectly, or leave non-factual statements unscored.
- Scores are deterministic heuristics, not calibrated confidence estimates or independently validated factual accuracy.
- Answers with no extracted claims are unscorable. `UNCERTAIN` means the available process did not establish support or contradiction; it does not mean false.
- The frontend targets a local backend URL and currently has no deployment-time API URL configuration.
- The repository does not include its large local Wikipedia/FEVER corpus, derived indexes, or benchmark run outputs; those require separate preparation and licensing review.

## Future enhancements

- Make the frontend API URL configurable for deployment.
- Add versioned, reproducible dependency constraints and documented supported Python versions.
- Improve evaluation with independently reviewed ground truth, calibration analysis, and repeatable public benchmark artifacts.
- Add retrieval provenance, freshness checks, and more robust evidence-relation evaluation.
- Provide deployment guidance and production-appropriate API access controls and CORS settings.

## Screenshots

No project screenshots were present in the inspected workspace, so none are included.
