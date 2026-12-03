"""Tests for Gemini transient-503 retry and provider-error classification."""
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from backend.llm_clients import (
    GEMINI_FALLBACK_MODEL,
    GEMINI_MODEL,
    _is_gemini_quota_or_rate_limit,
    _is_transient_gemini_unavailable,
    ask_gemini,
)
from backend.model_comparison.orchestrator import _provider_error_category


# ---------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------

class _FakeGeminiError(Exception):
    """Mimic google.genai.errors.ServerError attribute shape."""

    def __init__(self, code=None, status=None, message=""):
        super().__init__(message or f"{code} {status}")
        self.code = code
        self.status = status
        self.message = message


class _OkResponse:
    def __init__(self, text):
        self.text = text


def _fake_client(results):
    """Return a client whose models.generate_content yields each result in turn."""
    client = MagicMock()
    client.models.generate_content.side_effect = results
    return client


_503 = _FakeGeminiError(503, "UNAVAILABLE", "This model is currently experiencing high demand.")
_AUTH = _FakeGeminiError(401, "UNAUTHENTICATED", "Invalid API key provided.")
_NOT_FOUND = _FakeGeminiError(404, "NOT_FOUND", "models/gemini-3.7-flash is not found")
_QUOTA = _FakeGeminiError(429, "RESOURCE_EXHAUSTED", "User has exhausted their quota.")


class GeminiTransientErrorDetectionTests(unittest.TestCase):
    def test_detects_503_unavailable(self):
        self.assertTrue(_is_transient_gemini_unavailable(_503))

    def test_detects_unavailable_via_message(self):
        err = RuntimeError("503 UNAVAILABLE. high demand, try again later.")
        self.assertTrue(_is_transient_gemini_unavailable(err))

    def test_rejects_auth_error(self):
        self.assertFalse(_is_transient_gemini_unavailable(_AUTH))

    def test_rejects_model_not_found(self):
        self.assertFalse(_is_transient_gemini_unavailable(_NOT_FOUND))

    def test_rejects_quota_error(self):
        self.assertFalse(_is_transient_gemini_unavailable(_QUOTA))


class GeminiRetryTests(unittest.TestCase):
    def test_succeeds_on_first_attempt_no_retry(self):
        """TEST 1: One API call, answer returned normally."""
        client = _fake_client([_OkResponse("Hello!")])
        with patch("backend.llm_clients.gemini_client", client), \
             patch("backend.llm_clients.time.sleep") as sleep:
            answer = ask_gemini("Say hi")
        self.assertEqual(answer, "Hello!")
        self.assertEqual(client.models.generate_content.call_count, 1)
        sleep.assert_not_called()

    def test_retries_once_then_succeeds(self):
        """TEST 2: 503 once, then success -> retry occurs, answer succeeds."""
        client = _fake_client([_503, _OkResponse("Hello!")])
        with patch("backend.llm_clients.gemini_client", client), \
             patch("backend.llm_clients.GEMINI_MAX_RETRIES", 2), \
             patch("backend.llm_clients.GEMINI_RETRY_BASE_DELAY", 0.0), \
             patch("backend.llm_clients.time.sleep") as sleep:
            answer = ask_gemini("Say hi")
        self.assertEqual(answer, "Hello!")
        self.assertEqual(client.models.generate_content.call_count, 2)
        sleep.assert_called_once_with(0.0)

    def test_exhausts_retries_then_raises(self):
        """TEST 3: 503 on all attempts -> retry limit reached, exception propagates."""
        client = _fake_client([_503, _503, _503])
        with patch("backend.llm_clients.gemini_client", client), \
             patch("backend.llm_clients.GEMINI_MAX_RETRIES", 2), \
             patch("backend.llm_clients.GEMINI_RETRY_BASE_DELAY", 0.0), \
             patch("backend.llm_clients.time.sleep") as sleep:
            with self.assertRaises(_FakeGeminiError):
                ask_gemini("Say hi")
        # 1 initial + 2 retries
        self.assertEqual(client.models.generate_content.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_auth_error_does_not_retry(self):
        """TEST 4: Authentication/invalid-key error must not be retried."""
        client = _fake_client([_AUTH])
        with patch("backend.llm_clients.gemini_client", client), \
             patch("backend.llm_clients.time.sleep") as sleep:
            with self.assertRaises(_FakeGeminiError):
                ask_gemini("Say hi")
        self.assertEqual(client.models.generate_content.call_count, 1)
        sleep.assert_not_called()

    def test_model_not_found_does_not_retry(self):
        """TEST 5: Model-not-found error must not be retried."""
        client = _fake_client([_NOT_FOUND])
        with patch("backend.llm_clients.gemini_client", client), \
             patch("backend.llm_clients.time.sleep") as sleep:
            with self.assertRaises(_FakeGeminiError):
                ask_gemini("Say hi")
        self.assertEqual(client.models.generate_content.call_count, 1)
        sleep.assert_not_called()

    def test_quota_error_does_not_retry_same_model(self):
        """TEST 6: Insufficient quota must never be backoff-retried in place.

        Quota now triggers the one-shot Lite model fallback (covered by
        GeminiLiteFallbackTests) instead of a same-model backoff retry.
        """
        client = _fake_client([_QUOTA, _QUOTA])
        with patch("backend.llm_clients.gemini_client", client), \
             patch("backend.llm_clients.time.sleep") as sleep:
            with self.assertRaises(_FakeGeminiError):
                ask_gemini("Say hi")
        sleep.assert_not_called()
        models = [c.kwargs["model"] for c in client.models.generate_content.call_args_list]
        self.assertEqual(models[0], GEMINI_MODEL)
        self.assertNotIn(GEMINI_MODEL, models[1:])


class ProviderErrorCategoryTests(unittest.TestCase):
    def test_503_high_demand_classified_temporarily_unavailable(self):
        """TEST 7: 503/high-demand error maps to PROVIDER_TEMPORARILY_UNAVAILABLE."""
        self.assertEqual(
            _provider_error_category(_503),
            "PROVIDER_TEMPORARILY_UNAVAILABLE",
        )

    def test_503_message_without_attributes_classified_temporarily_unavailable(self):
        err = RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand.")
        self.assertEqual(
            _provider_error_category(err),
            "PROVIDER_TEMPORARILY_UNAVAILABLE",
        )

    def test_other_provider_errors_keep_existing_categories(self):
        self.assertEqual(
            _provider_error_category(_AUTH),
            "AUTHENTICATION_FAILED",
        )
        self.assertEqual(
            _provider_error_category(_NOT_FOUND),
            "MODEL_UNAVAILABLE",
        )
        # A quota message is never classified as temporary unavailability.
        self.assertNotEqual(
            _provider_error_category(_QUOTA),
            "PROVIDER_TEMPORARILY_UNAVAILABLE",
        )
        # The existing keyword path still maps quota to INSUFFICIENT_CREDITS.
        quota_keyword = _FakeGeminiError(429, "RESOURCE_EXHAUSTED", "insufficient_quota")
        self.assertEqual(
            _provider_error_category(quota_keyword),
            "INSUFFICIENT_CREDITS",
        )
        self.assertEqual(
            _provider_error_category(RuntimeError("timeout during connect")),
            "CONNECTION_FAILED",
        )
        self.assertEqual(
            _provider_error_category(RuntimeError("credit_balance_exhausted")),
            "INSUFFICIENT_CREDITS",
        )


class FrontendMessageTests(unittest.TestCase):
    def test_provider_message_maps_temporary_unavailable(self):
        """TEST 8: frontend providerMessage() maps the new category."""

        js_path = Path(__file__).resolve().parent.parent / "frontend" / "script.js"
        source = js_path.read_text(encoding="utf-8")

        self.assertIn("provider_temporarily_unavailable", source)
        self.assertIn(
            "Model temporarily unavailable \u2014 the provider is experiencing high demand.",
            source,
        )


class GeminiLiteFallbackDetectionTests(unittest.TestCase):
    """The fallback trigger predicate must fire only on quota/rate limits."""

    def test_quota_error_is_detected(self):
        self.assertTrue(_is_gemini_quota_or_rate_limit(_QUOTA))

    def test_503_unavailable_is_not_quota(self):
        self.assertFalse(_is_gemini_quota_or_rate_limit(_503))

    def test_auth_error_is_not_quota(self):
        self.assertFalse(_is_gemini_quota_or_rate_limit(_AUTH))

    def test_model_not_found_is_not_quota(self):
        self.assertFalse(_is_gemini_quota_or_rate_limit(_NOT_FOUND))

    def test_malformed_and_server_errors_are_not_quota(self):
        self.assertFalse(_is_gemini_quota_or_rate_limit(RuntimeError("Bad Request")))
        self.assertFalse(
            _is_gemini_quota_or_rate_limit(
                _FakeGeminiError(500, "INTERNAL", "Internal error encountered.")
            )
        )

    def test_rate_limit_message_is_detected(self):
        self.assertTrue(
            _is_gemini_quota_or_rate_limit(
                RuntimeError("429 TOO_MANY_REQUESTS. Rate limit exceeded.")
            )
        )


class GeminiLiteFallbackTests(unittest.TestCase):
    def test_quota_error_retries_once_with_lite_model(self):
        """429 on the primary model retries the same prompt on Lite once."""
        client = _fake_client([_QUOTA, _OkResponse("lite answer")])
        with patch("backend.llm_clients.gemini_client", client), \
             patch("backend.llm_clients.GEMINI_MODEL", "gemini-3.5-flash"), \
             patch("backend.llm_clients.GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite"):
            answer = ask_gemini("Say hi")
        self.assertEqual(answer, "lite answer")
        self.assertEqual(client.models.generate_content.call_count, 2)
        first = client.models.generate_content.call_args_list[0].kwargs
        second = client.models.generate_content.call_args_list[1].kwargs
        self.assertEqual(first["model"], "gemini-3.5-flash")
        self.assertEqual(second["model"], "gemini-3.5-flash-lite")
        self.assertEqual(second["contents"], "Say hi")

    def test_fallback_attempt_is_logged(self):
        """The fallback attempt is visible in logs/terminal output."""
        client = _fake_client([_QUOTA, _OkResponse("lite answer")])
        with patch("backend.llm_clients.gemini_client", client), \
             patch("builtins.print") as printed:
            ask_gemini("Say hi")
        logged = "\n".join(str(c) for c in printed.call_args_list)
        self.assertIn("quota", logged.lower())
        self.assertIn("Lite", logged)

    def test_quota_error_never_sleeps_or_retries_primary_model(self):
        """The Lite swap is not a backoff retry: no sleep, no second primary call."""
        client = _fake_client([_QUOTA, _OkResponse("lite answer")])
        with patch("backend.llm_clients.gemini_client", client), \
             patch("backend.llm_clients.time.sleep") as sleep:
            ask_gemini("Say hi")
        sleep.assert_not_called()
        models = [c.kwargs["model"] for c in client.models.generate_content.call_args_list]
        self.assertEqual(models[0], GEMINI_MODEL)
        self.assertNotIn(GEMINI_MODEL, models[1:])
        self.assertEqual(models[1], GEMINI_FALLBACK_MODEL)

    def test_auth_error_does_not_use_lite_model(self):
        client = _fake_client([_AUTH])
        with patch("backend.llm_clients.gemini_client", client):
            with self.assertRaises(_FakeGeminiError):
                ask_gemini("Say hi")
        self.assertEqual(client.models.generate_content.call_count, 1)

    def test_503_does_not_use_lite_model(self):
        client = _fake_client([_503, _OkResponse("ok")])
        with patch("backend.llm_clients.gemini_client", client), \
             patch("backend.llm_clients.GEMINI_RETRY_BASE_DELAY", 0.0), \
             patch("backend.llm_clients.time.sleep"):
            answer = ask_gemini("Say hi")
        self.assertEqual(answer, "ok")
        models = [c.kwargs["model"] for c in client.models.generate_content.call_args_list]
        self.assertEqual(models, [GEMINI_MODEL, GEMINI_MODEL])

    def test_lite_failure_preserves_original_error(self):
        """Both models quota-limited -> the Lite error still propagates."""
        lite_error = _FakeGeminiError(
            429, "RESOURCE_EXHAUSTED", "insufficient_quota: Lite model quota exhausted."
        )
        client = _fake_client([_QUOTA, lite_error])
        with patch("backend.llm_clients.gemini_client", client), \
             patch("backend.llm_clients.GEMINI_MODEL", "gemini-3.5-flash"), \
             patch("backend.llm_clients.GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite"):
            with self.assertRaises(_FakeGeminiError) as ctx:
                ask_gemini("Say hi")
        self.assertEqual(client.models.generate_content.call_count, 2)
        self.assertIs(ctx.exception, lite_error)
        # The error is surfaced as-is so the orchestrator still classifies it.
        self.assertEqual(
            _provider_error_category(ctx.exception),
            "INSUFFICIENT_CREDITS",
        )

    def test_fallback_disabled_when_models_match(self):
        """No swap when GEMINI_FALLBACK_MODEL equals the primary model."""
        client = _fake_client([_QUOTA])
        with patch("backend.llm_clients.gemini_client", client), \
             patch("backend.llm_clients.GEMINI_MODEL", "gemini-3.5-flash"), \
             patch("backend.llm_clients.GEMINI_FALLBACK_MODEL", "gemini-3.5-flash"):
            with self.assertRaises(_FakeGeminiError):
                ask_gemini("Say hi")
        self.assertEqual(client.models.generate_content.call_count, 1)


if __name__ == "__main__":
    unittest.main()