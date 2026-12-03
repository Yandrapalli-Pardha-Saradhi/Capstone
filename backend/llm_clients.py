import os
import re
import time
from pathlib import Path
from dotenv import load_dotenv
try:
    from openai import OpenAI
    import httpx as httpx2
except ImportError:
    OpenAI = None
    httpx2 = None

try:
    from google import genai
    from google.genai import types as genai_types
except ImportError:
    genai = None
    genai_types = None


# ============================================================
# ENVIRONMENT CONFIGURATION
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BACKEND_DIR.parent

# Prefer backend/.env if present.
# Otherwise use project-root/.env.
BACKEND_ENV = BACKEND_DIR / ".env"
PROJECT_ENV = PROJECT_DIR / ".env"

if BACKEND_ENV.exists():
    ENV_FILE = BACKEND_ENV
elif PROJECT_ENV.exists():
    ENV_FILE = PROJECT_ENV
else:
    ENV_FILE = PROJECT_ENV

load_dotenv(ENV_FILE)


# ============================================================
# API KEYS
# ============================================================

# GPT runs through Groq's OpenAI-compatible endpoint.
# The official OpenAI key is retained only for backwards compatibility and
# is NOT used for GPT generation anymore.
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
XAI_API_KEY = os.getenv("XAI_API_KEY")

# GROK_API_KEY is the canonical Grok key; XAI_API_KEY remains an accepted
# legacy alias so existing installations keep working unchanged.
GROK_API_KEY = os.getenv("GROK_API_KEY") or os.getenv("XAI_API_KEY")

# Keep model/provider requests independent from an unavailable system proxy.
# This is scoped to these API SDK clients only; it neither modifies the
# process environment nor changes proxy behavior for any other component.
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))

# Gemini transient-overload retry. Only 503/UNAVAILABLE responses are retried
# with exponential backoff (base delay doubles each attempt). Other errors
# (auth, invalid key, model-not-found, insufficient quota, arbitrary
# exceptions) fail immediately without retry.
GEMINI_MAX_RETRIES = int(os.getenv("GEMINI_MAX_RETRIES", "2"))
GEMINI_RETRY_BASE_DELAY = float(os.getenv("GEMINI_RETRY_BASE_DELAY", "2"))

# Grok/OpenRouter transient retry. Only connection/timeout transport
# failures and upstream 503 overload answers are retried with exponential
# backoff (base delay doubles each attempt). Rate limits (HTTP 429, e.g.
# the OpenRouter free-tier daily cap), auth failures, and model errors
# fail immediately without retry: hammering a daily cap only wastes the
# remaining quota and a bad key never recovers.
GROK_MAX_RETRIES = int(os.getenv("GROK_MAX_RETRIES", "2"))
GROK_RETRY_BASE_DELAY = float(os.getenv("GROK_RETRY_BASE_DELAY", "2"))

# Gemini model fallback for quota/rate-limit exhaustion only.
# If GEMINI_MODEL hits 429/quota, retry the SAME request once with the Lite
# model under the same Gemini provider. Never used for auth, model-not-found,
# malformed requests, or unrelated 4xx/5xx responses.
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite")

# GPT (GPT-OSS 120B) through Groq's documented OpenAI-compatible endpoint.
# https://api.groq.com/openai/v1  |  model: openai/gpt-oss-120b  |  key: https://console.groq.com/keys
GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

# Gemini (Google GenAI) is unchanged.
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.7-flash")

# Grok-2 through xAI's documented OpenAI-compatible endpoint.
# https://api.x.ai/v1  |  model: grok-2  |  key: https://console.x.ai
GROK_BASE_URL = os.getenv("GROK_BASE_URL", "https://api.x.ai/v1")
GROK_MODEL = os.getenv("GROK_MODEL", "grok-2")

# OpenRouter (OpenAI-compatible) as the replacement backend for the Grok
# provider slot. The model comes entirely from OPENROUTER_MODEL; nothing is
# hard-coded here. Get a key at: https://openrouter.ai/keys
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "")
OPENROUTER_HTTP_REFERER = os.getenv("OPENROUTER_HTTP_REFERER", "")
OPENROUTER_APP_TITLE = os.getenv("OPENROUTER_APP_TITLE", "")


# ============================================================
# CLIENTS
# ============================================================

def _openai_http_client():
    if httpx2 is None:
        return None
    return httpx2.Client(trust_env=False, timeout=LLM_TIMEOUT_SECONDS)


groq_client = (
    OpenAI(
        api_key=GROQ_API_KEY,
        base_url=GROQ_BASE_URL,
        http_client=_openai_http_client(),
    )
    if GROQ_API_KEY and OpenAI and httpx2 else None
)
gemini_client = (
    genai.Client(
        api_key=GEMINI_API_KEY,
        http_options=genai_types.HttpOptions(
            client_args={"trust_env": False, "timeout": int(LLM_TIMEOUT_SECONDS * 1000)}
        ),
    )
    if GEMINI_API_KEY and genai and genai_types else None
)
# Grok-path clients (legacy xAI slot + OpenRouter replacement): SDK-level
# retries are disabled because _grok_completion_with_retry owns retrying
# (stacking both layers would multiply network attempts). Each single
# attempt stays bounded by LLM_TIMEOUT_SECONDS via the shared httpx client.
grok_client = (
    OpenAI(
        api_key=GROK_API_KEY,
        base_url=GROK_BASE_URL,
        http_client=_openai_http_client(),
        max_retries=0,
    )
    if GROK_API_KEY and OpenAI and httpx2 else None
)

openrouter_client = (
    OpenAI(
        api_key=OPENROUTER_API_KEY,
        base_url=OPENROUTER_BASE_URL,
        http_client=_openai_http_client(),
        max_retries=0,
    )
    if OPENROUTER_API_KEY and OpenAI and httpx2 else None
)


def _openrouter_headers() -> dict:
    """Optional OpenRouter attribution headers (key is never included)."""
    headers = {}
    if OPENROUTER_HTTP_REFERER:
        headers["HTTP-Referer"] = OPENROUTER_HTTP_REFERER
    if OPENROUTER_APP_TITLE:
        headers["X-Title"] = OPENROUTER_APP_TITLE
    return headers


def provider_diagnostics():
    """Return safe static provider readiness data without exposing secrets."""
    return {
        "gpt": {
            "configured": bool(GROQ_API_KEY), "sdk_available": OpenAI is not None and httpx2 is not None,
            "initialized": groq_client is not None, "model": GROQ_MODEL, "base_url": GROQ_BASE_URL,
        },
        "gemini": {
            "configured": bool(GEMINI_API_KEY), "sdk_available": genai is not None and genai_types is not None,
            "initialized": gemini_client is not None, "model": GEMINI_MODEL,
        },
        "grok": {
            "configured": bool(GROK_API_KEY) or bool(OPENROUTER_API_KEY), "sdk_available": OpenAI is not None and httpx2 is not None,
            "initialized": grok_client is not None or openrouter_client is not None,
            "model": OPENROUTER_MODEL if OPENROUTER_API_KEY else GROK_MODEL,
            "base_url": OPENROUTER_BASE_URL if OPENROUTER_API_KEY else GROK_BASE_URL,
            "backend": "openrouter" if OPENROUTER_API_KEY else "xai",
        },
        "openrouter": {
            "configured": bool(OPENROUTER_API_KEY), "sdk_available": OpenAI is not None and httpx2 is not None,
            "initialized": openrouter_client is not None, "model": OPENROUTER_MODEL, "base_url": OPENROUTER_BASE_URL,
        },
    }


# ============================================================
# MODEL FUNCTIONS
# ============================================================

def _redact_secrets(text: str) -> str:
    """Remove credential-looking substrings from provider-supplied text."""
    return re.sub(
        r"\b(?:sk|pk|or|xai|gsk)[-_][A-Za-z0-9._-]{8,}|\bBearer\s+\S+",
        "[REDACTED]",
        text,
    )


def _provider_error_text(error) -> str:
    """Return a short, secret-free ``message`` / ``code`` summary for a provider error.

    OpenAI-compatible providers (Groq/OpenRouter) may answer with a populated
    ``error`` object and no choices. The shape varies (flat dict, nested dict,
    plain string), so every branch degrades to ``str(error)`` instead of
    raising a second error while reporting the first.
    """
    if isinstance(error, dict):
        message = error.get("message") or error.get("detail") or ""
        if not message and error.get("error"):
            return _provider_error_text(error["error"])
        code = error.get("code") or error.get("status")
    else:
        message = error or ""
        code = None

    message = _redact_secrets(str(message)).strip()
    code_text = str(code).strip() if code not in (None, "") else ""
    if not message:
        message = "Provider returned an unspecified error"
    return f"({code_text}) {message}" if code_text else message


def _completion_text(response) -> str:
    # A provider can return a populated ``error`` with no ``choices`` (for
    # example an OpenRouter upstream overload). Indexing ``response.choices``
    # then raises TypeError, which was not caught here and hid the real
    # provider message behind "'NoneType' object is not subscriptable".
    # Surface the provider's own message and code instead.
    error = getattr(response, "error", None)
    choices = getattr(response, "choices", None)
    if error and not choices:
        raise RuntimeError(f"Provider error {_provider_error_text(error)}")
    try:
        content = response.choices[0].message.content
    except (IndexError, AttributeError, TypeError):
        content = None
    if not content or not content.strip():
        raise RuntimeError("Model returned an empty completion")
    return content


def ask_gpt(question):
    if groq_client is None:
        raise RuntimeError("OpenAI SDK or GROQ_API_KEY is not configured")
    response = groq_client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "user", "content": question}]
    )

    return _completion_text(response)


def _is_transient_gemini_unavailable(exc: Exception) -> bool:
    """Return True only for transient Gemini 503/UNAVAILABLE overload errors.

    Authentication failures, invalid API keys, model-not-found, and
    insufficient-quota responses must NOT be retried, so this helper is
    deliberately narrow: it accepts only an HTTP 503 status, an explicit
    ``UNAVAILABLE`` status, or a message that names both 503 and
    unavailable/high-demand.
    """
    code = getattr(exc, "code", None)
    status = getattr(exc, "status", None)
    message = str(exc).lower()
    try:
        code_int = int(code)
    except (TypeError, ValueError):
        code_int = None
    if code_int == 503:
        return True
    if isinstance(status, str) and status.upper() == "UNAVAILABLE":
        return True
    if "503" in message and (
        "unavailable" in message or "high demand" in message
    ):
        return True
    return False


def _is_gemini_quota_or_rate_limit(exc: Exception) -> bool:
    """Return True only for genuine Gemini quota/rate-limit exhaustion.

    Accepted signals: HTTP 429, RESOURCE_EXHAUSTED status, or a message
    naming quota exhaustion / rate limiting / too many requests. Auth,
    model-not-found, malformed requests, and unrelated 4xx/5xx must NOT
    trigger the Lite fallback.
    """
    code = getattr(exc, "code", None)
    status = getattr(exc, "status", None)
    message = str(exc).lower()
    try:
        code_int = int(code)
    except (TypeError, ValueError):
        code_int = None
    if code_int == 429:
        return True
    if isinstance(status, str) and status.upper() in {"RESOURCE_EXHAUSTED"}:
        return True
    quota_markers = (
        "quota", "rate limit", "rate-limit", "ratelimit",
        "too many requests", "exhausted", "quota exceeded",
        "resource exhausted", "429",
    )
    auth_markers = (
        "invalid api key", "unauthenticated", "authentication",
        "permission denied", "unauthorized",
    )
    if any(marker in message for marker in auth_markers):
        return False
    return any(marker in message for marker in quota_markers)


def ask_gemini(question):
    if gemini_client is None:
        raise RuntimeError("Google GenAI SDK or GEMINI_API_KEY is not configured")
    delay = GEMINI_RETRY_BASE_DELAY
    attempt = 0
    fallback_attempted = False
    while True:
        try:
            response = gemini_client.models.generate_content(
                model=GEMINI_MODEL,
                contents=question
            )
            return response.text
        except Exception as exc:
            if (
                not fallback_attempted
                and GEMINI_FALLBACK_MODEL
                and GEMINI_FALLBACK_MODEL != GEMINI_MODEL
                and _is_gemini_quota_or_rate_limit(exc)
            ):
                fallback_attempted = True
                print(
                    "Gemini 3.5 Flash hit its quota/rate limit; "
                    "retrying the same request once with Gemini 3.5 Flash Lite."
                )
                try:
                    response = gemini_client.models.generate_content(
                        model=GEMINI_FALLBACK_MODEL,
                        contents=question
                    )
                    return response.text
                except Exception:
                    raise
            if attempt >= GEMINI_MAX_RETRIES or not _is_transient_gemini_unavailable(exc):
                raise
            time.sleep(delay)
            delay *= 2
            attempt += 1


def _is_transient_grok_error(exc: Exception) -> bool:
    """Return True only for retryable Grok/OpenRouter transport failures.

    Connection resets, connect timeouts, and upstream 503 overload answers
    recover on their own, so they are retried with backoff. Rate limits
    (429, e.g. the OpenRouter free-tier daily cap), authentication
    failures, and model errors must NOT be retried: retrying a daily cap
    only burns the remaining quota and a bad key never recovers.
    """
    if type(exc).__name__ in {"APIConnectionError", "APITimeoutError"}:
        return True
    message = str(exc).lower()
    permanent_markers = (
        "rate limit", "rate-limit", "ratelimit", "too many requests",
        "error code: 429", "invalid api key", "authentication",
        "unauthorized", "does not exist",
    )
    if any(marker in message for marker in permanent_markers):
        return False
    if any(marker in message for marker in ("connection", "timeout")):
        return True
    code = getattr(exc, "code", None)
    try:
        code_int = int(code)
    except (TypeError, ValueError):
        code_int = None
    if code_int == 503:
        return True
    return "503" in message and (
        "unavailable" in message
        or "high demand" in message
        or "upstream" in message
    )


def _grok_completion_with_retry(send, label):
    """Run one Grok completion, retrying only transient transport failures.

    ``send`` performs the provider call and ``_completion_text`` validates
    the response; both sit inside the retry window so an upstream-503 error
    payload surfaced by ``_completion_text`` is retried too. Permanent
    errors (rate limits, auth, model, empty completion) are re-raised
    immediately.
    """
    delay = GROK_RETRY_BASE_DELAY
    attempt = 0
    while True:
        try:
            return _completion_text(send())
        except Exception as exc:
            if attempt >= GROK_MAX_RETRIES or not _is_transient_grok_error(exc):
                raise
            print(
                f"[{label}] transient provider error; retry {attempt + 1}/"
                f"{GROK_MAX_RETRIES} in {delay:g}s: "
                f"{_redact_secrets(str(exc))[:200]}"
            )
            time.sleep(delay)
            delay *= 2
            attempt += 1


def ask_grok(question):
    # OpenRouter is the replacement backend for the Grok provider slot when
    # configured; the legacy xAI client is kept as a fallback. The function
    # name, signature, and return schema (plain generated text) are
    # unchanged; transient transport failures are retried with backoff by
    # _grok_completion_with_retry while rate limits and other permanent
    # errors still surface immediately.
    if openrouter_client is not None:
        if not OPENROUTER_MODEL:
            raise RuntimeError("OPENROUTER_MODEL is not configured")

        def send():
            return openrouter_client.chat.completions.create(
                model=OPENROUTER_MODEL,
                messages=[{"role": "user", "content": question}],
                extra_headers=_openrouter_headers() or None,
            )

        return _grok_completion_with_retry(send, "grok/openrouter")
    if grok_client is None:
        raise RuntimeError("OpenAI SDK or GROK_API_KEY is not configured")

    def send_legacy():
        return grok_client.chat.completions.create(
            model=GROK_MODEL,
            messages=[{"role": "user", "content": question}]
        )

    return _grok_completion_with_retry(send_legacy, "grok/xai")
