from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware

from backend.llm_clients import (
    ask_gpt,
    ask_gemini,
    ask_grok,
    gemini_client,
    GEMINI_MODEL,
    provider_diagnostics
)

from backend.verification.claim_extractor import ClaimExtractor
from backend.verification.response_verifier import ResponseVerifier
from backend.model_comparison.orchestrator import ModelComparisonOrchestrator, ModelDefinition

from backend.response_scoring import (
    verify_response_with_existing_engine,
    compare_model_results
)


# ============================================================
# FASTAPI APPLICATION
# ============================================================

app = FastAPI(
    title="AI Response Verification System",
    description=(
        "Multi-LLM response verification and credibility "
        "assessment system"
    ),
    version="1.0.0"
)


# ============================================================
# CORS CONFIGURATION
# ============================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# REQUEST MODEL
# ============================================================

class QueryRequest(BaseModel):
    question: str


class VerifyRequest(BaseModel):
    response: str = Field(..., min_length=1, max_length=12000)


class CompareRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)


# ============================================================
# INITIALIZE CLAIM EXTRACTOR
# ============================================================

claim_extractor = ClaimExtractor(
    gemini_client,
    model=GEMINI_MODEL
)
response_verifier = ResponseVerifier(claim_extractor)
comparison_orchestrator = ModelComparisonOrchestrator(
    response_verifier,
    [
        ModelDefinition("gpt", "GPT-OSS 120B", ask_gpt),
        ModelDefinition("gemini", "Gemini", ask_gemini),
        ModelDefinition("grok", "Grok-2", ask_grok),
    ],
)


# ============================================================
# HOME ROUTE
# ============================================================

@app.get("/")
def home():

    return {
        "message": "AI Response Verification API is running",
        "version": "1.0.0",
        "features": [
            "Multi-LLM responses",
            "Claim extraction",
            "Web evidence verification",
            "Response-level scoring",
            "Model comparison"
        ]
    }


@app.get("/health")
def health():
    """Lightweight health check that never performs provider calls."""
    return {"status": "ok", "service": "ai-response-verifier"}


@app.get("/providers")
def providers():
    """Static provider readiness (no secrets, no provider calls)."""
    return provider_diagnostics()


@app.post("/verify")
async def verify_response(request: VerifyRequest):
    """Verify one supplied AI response through extraction and Tavily evidence."""
    try:
        # Retrieval is synchronous by design (provider-delay safe); move it to
        # FastAPI's worker pool so this endpoint does not block the event loop.
        return await run_in_threadpool(response_verifier.verify, request.response)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"Verification could not complete: {type(error).__name__}: {error}",
        ) from error


@app.post("/compare")
async def compare_answers(request: CompareRequest):
    """Ask each configured model one question, then verify and rank answers."""
    try:
        return await run_in_threadpool(comparison_orchestrator.compare, request.question)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"Model comparison could not complete: {type(error).__name__}: {error}",
        ) from error


# ============================================================
# VERIFY ONE MODEL RESPONSE
# ============================================================

def verify_model_response(
    model_name: str,
    response: str
):
    """
    Run the complete verification pipeline for one AI model.

    Pipeline:

        AI Response
             ↓
        Claim Extraction
             ↓
        Web Evidence Retrieval
             ↓
        Claim Verification
             ↓
        Response-Level Scoring
    """

    try:

        verification = verify_response_with_existing_engine(
            response=response,
            claim_extractor=claim_extractor
        )

        # ----------------------------------------------------
        # Verification failed
        # ----------------------------------------------------

        if verification.get("error"):

            return {
                "status": "verification_failed",
                "model": model_name,
                "response": response,
                "claims": [],
                "response_verdict": {
                    "verdict": "UNCERTAIN"
                },
                "response_score": {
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
                    "total_claims": 0
                },
                "error": verification.get("error")
            }

        # ----------------------------------------------------
        # Successful verification
        # ----------------------------------------------------

        return {
            "status": "verified",
            "model": model_name,
            "response": response,

            # Claim-level verification
            "claims": verification.get(
                "claims",
                []
            ),

            # Existing verifier result
            "response_verdict": verification.get(
                "response_verdict",
                {}
            ),

            # Phase 7 scoring
            "response_score": verification.get(
                "response_score",
                {}
            )
        }

    except Exception as error:

        print()
        print("=" * 80)
        print(f"VERIFICATION ERROR — {model_name.upper()}")
        print("=" * 80)
        print(
            f"Error Type : {type(error).__name__}"
        )
        print(
            f"Error      : {error}"
        )
        print("=" * 80)
        print()

        return {
            "status": "verification_failed",
            "model": model_name,
            "response": response,
            "claims": [],
            "response_verdict": {
                "verdict": "UNCERTAIN"
            },
            "response_score": {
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
                "total_claims": 0
            },
            "error": str(error)
        }


# ============================================================
# ASK ALL AVAILABLE MODELS
# ============================================================

@app.post("/ask")
def ask_models(request: QueryRequest):

    question = request.question.strip()

    # --------------------------------------------------------
    # Validate question
    # --------------------------------------------------------

    if not question:

        return {
            "error": "Question cannot be empty"
        }


    # --------------------------------------------------------
    # Raw model responses
    # --------------------------------------------------------

    raw_responses = {}


    # ========================================================
    # GPT
    # ========================================================

    try:

        print()
        print("=" * 80)
        print("GENERATING GPT RESPONSE")
        print("=" * 80)

        gpt_response = ask_gpt(question)

        raw_responses["gpt"] = {
            "status": "success",
            "response": gpt_response
        }

    except Exception as error:

        print(
            f"GPT ERROR: {error}"
        )

        raw_responses["gpt"] = {
            "status": "unavailable",
            "response": None,
            "error": str(error)
        }


    # ========================================================
    # GEMINI
    # ========================================================

    try:

        print()
        print("=" * 80)
        print("GENERATING GEMINI RESPONSE")
        print("=" * 80)

        gemini_response = ask_gemini(question)

        raw_responses["gemini"] = {
            "status": "success",
            "response": gemini_response
        }

    except Exception as error:

        print(
            f"GEMINI ERROR: {error}"
        )

        raw_responses["gemini"] = {
            "status": "unavailable",
            "response": None,
            "error": str(error)
        }


    # ========================================================
    # GROK
    # ========================================================

    try:

        print()
        print("=" * 80)
        print("GENERATING GROK RESPONSE")
        print("=" * 80)

        grok_response = ask_grok(question)

        raw_responses["grok"] = {
            "status": "success",
            "response": grok_response
        }

    except Exception as error:

        print(
            f"GROK ERROR: {error}"
        )

        raw_responses["grok"] = {
            "status": "unavailable",
            "response": None,
            "error": str(error)
        }


    # ========================================================
    # VERIFY EACH MODEL
    # ========================================================

    verified_results = {}


    # ========================================================
    # GPT VERIFICATION
    # ========================================================

    if (
        raw_responses.get("gpt", {}).get("status")
        == "success"
    ):

        verified_results["gpt"] = (
            verify_model_response(
                model_name="gpt",
                response=raw_responses["gpt"]["response"]
            )
        )

    else:

        verified_results["gpt"] = {
            "status": "unavailable",
            "model": "gpt",
            "response": None,
            "claims": [],
            "response_score": {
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
                "total_claims": 0
            }
        }


    # ========================================================
    # GEMINI VERIFICATION
    # ========================================================

    if (
        raw_responses.get("gemini", {}).get("status")
        == "success"
    ):

        verified_results["gemini"] = (
            verify_model_response(
                model_name="gemini",
                response=raw_responses["gemini"]["response"]
            )
        )

    else:

        verified_results["gemini"] = {
            "status": "unavailable",
            "model": "gemini",
            "response": None,
            "claims": [],
            "response_score": {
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
                "total_claims": 0
            }
        }


    # ========================================================
    # GROK VERIFICATION
    # ========================================================

    if (
        raw_responses.get("grok", {}).get("status")
        == "success"
    ):

        verified_results["grok"] = (
            verify_model_response(
                model_name="grok",
                response=raw_responses["grok"]["response"]
            )
        )

    else:

        verified_results["grok"] = {
            "status": "unavailable",
            "model": "grok",
            "response": None,
            "claims": [],
            "response_score": {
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
                "total_claims": 0
            }
        }


    # ========================================================
    # MODEL COMPARISON
    # ========================================================

    try:

        comparison = compare_model_results(
            verified_results
        )

    except Exception as error:

        print()
        print("=" * 80)
        print("MODEL COMPARISON ERROR")
        print("=" * 80)
        print(
            f"Error Type : {type(error).__name__}"
        )
        print(
            f"Error      : {error}"
        )
        print("=" * 80)
        print()

        comparison = {
            "models": {},
            "ranking": [],
            "most_credible_model": None,
            "tie": False,
            "comparison_basis": []
        }


    # ========================================================
    # FINAL RESPONSE
    # ========================================================

    return {
        "question": question,

        "responses": verified_results,

        "comparison": comparison
    }
