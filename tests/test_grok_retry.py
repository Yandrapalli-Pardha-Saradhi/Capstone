"""Tests for Grok/OpenRouter transient retry and rate-limit classification.

Covers the fixes for the observed failure mode where OpenRouter free-tier
429 responses ("Rate limit exceeded: free-models-per-day") were collapsed
into a generic connection error by the model-comparison error classifier.
"""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from backend.llm_clients import _is_transient_grok_error, ask_grok
from backend.model_comparison.orchestrator import _provider_error_category


class _OkCompletion:
    def __init__(self, text):
        self.error = None
        self.choices = [SimpleNamespace(message=SimpleNamespace(content=text))]


class _CodedError(Exception):
    """Provider-style exception carrying .code/.status attributes."""

    def __init__(self, message, code=None, status=None):
        super().__init__(message)
        self.code = code
        self.status = status


def _fake_openrouter_client(results):
    client = MagicMock()
    client.chat.completions.create.side_effect = results
    return client


# Error shapes observed in evaluate/research_runs/20260928T100424Z/C.json.
_CONNECT = RuntimeError("APIConnectionError: Connection error.")
_RATE_LIMIT = RuntimeError(
    "RateLimitError: Error code: 429 - {'error': {'message': "
    "'Rate limit exceeded: free-models-per-day. Add 10 credits to unlock "
    "1000 free model requests per day', 'code': 429, 'metadata': "
    "{'limit_source': 'openrouter_free_tier_daily'}}}"
)
_UPSTREAM_503 = RuntimeError(
    "Provider error (503) Upstream error from Nvidia: Service unavailable "
    "due to high demand"
)
_AUTH = RuntimeError("Error code: 401 - Invalid API key provided.")


def _ask_with(client, retries=2, base_delay=0.0):
    """Run ask_grok against a fake OpenRouter client with fast retries."""
    with patch("backend.llm_clients.openrouter_client", client), \
            patch("backend.llm_clients.OPENROUTER_MODEL", "test-model"), \
            patch("backend.llm_clients.GROK_MAX_RETRIES", retries), \
            patch("backend.llm_clients.GROK_RETRY_BASE_DELAY", base_delay), \
            patch("backend.llm_clients.time.sleep") as sleep:
        answer = ask_grok("Say hi")
    return answer, sleep


class GrokTransientErrorDetectionTests(unittest.TestCase):
    """_is_transient_grok_error decides what is safe to retry."""

    def test_connection_error_is_transient(self):
        self.assertTrue(_is_transient_grok_error(_CONNECT))

    def test_connection_error_by_type_name_is_transient(self):
        class APIConnectionError(Exception):
            pass

        self.assertTrue(_is_transient_grok_error(APIConnectionError("boom")))

    def test_upstream_503_payload_is_transient(self):
        self.assertTrue(_is_transient_grok_error(_UPSTREAM_503))

    def test_rate_limit_is_not_transient(self):
        self.assertFalse(_is_transient_grok_error(_RATE_LIMIT))

    def test_auth_error_is_not_transient(self):
        self.assertFalse(_is_transient_grok_error(_AUTH))

    def test_bare_429_code_is_not_transient(self):
        self.assertFalse(_is_transient_grok_error(_CodedError("throttled", code=429)))


class GrokRetryTests(unittest.TestCase):
    """ask_grok retries transient transport failures only."""

    def test_connection_error_retries_then_succeeds(self):
        client = _fake_openrouter_client([_CONNECT, _OkCompletion("Hello!")])
        answer, sleep = _ask_with(client)
        self.assertEqual(answer, "Hello!")
        self.assertEqual(client.chat.completions.create.call_count, 2)
        sleep.assert_called_once_with(0.0)

    def test_rate_limit_fails_immediately_without_retry(self):
        client = _fake_openrouter_client([_RATE_LIMIT])
        with self.assertRaises(RuntimeError):
            _ask_with(client)
        self.assertEqual(client.chat.completions.create.call_count, 1)

    def test_upstream_503_is_retried(self):
        client = _fake_openrouter_client([_UPSTREAM_503, _OkCompletion("ok")])
        answer, _sleep = _ask_with(client)
        self.assertEqual(answer, "ok")
        self.assertEqual(client.chat.completions.create.call_count, 2)

    def test_retries_exhausted_propagates_original_error(self):
        client = _fake_openrouter_client([_CONNECT, _CONNECT, _CONNECT])
        with self.assertRaises(RuntimeError):
            _ask_with(client, retries=2)
        self.assertEqual(client.chat.completions.create.call_count, 3)

    def test_auth_error_is_not_retried(self):
        client = _fake_openrouter_client([_AUTH])
        with self.assertRaises(RuntimeError):
            _ask_with(client)
        self.assertEqual(client.chat.completions.create.call_count, 1)


class GrokErrorCategoryTests(unittest.TestCase):
    """The orchestrator classifier surfaces rate limits as their own category."""

    def test_openrouter_429_is_rate_limited(self):
        self.assertEqual(
            _provider_error_category(_RATE_LIMIT), "PROVIDER_RATE_LIMITED"
        )

    def test_bare_429_status_code_is_rate_limited(self):
        self.assertEqual(
            _provider_error_category(_CodedError("throttled", code=429)),
            "PROVIDER_RATE_LIMITED",
        )

    def test_too_many_requests_wording_is_rate_limited(self):
        self.assertEqual(
            _provider_error_category(RuntimeError("HTTP 429 Too Many Requests")),
            "PROVIDER_RATE_LIMITED",
        )

    def test_connection_error_stays_connection_failed(self):
        self.assertEqual(
            _provider_error_category(
                RuntimeError("APIConnectionError: Connection error.")
            ),
            "CONNECTION_FAILED",
        )

    def test_exhausted_quota_still_reports_insufficient_credits(self):
        # Credit checks run before the 429 check, so an OpenAI-style
        # insufficient_quota 429 keeps its existing category.
        self.assertEqual(
            _provider_error_category(
                RuntimeError(
                    "Error code: 429 - {'error': {'type': 'insufficient_quota'}}"
                )
            ),
            "INSUFFICIENT_CREDITS",
        )

    def test_503_high_demand_stays_temporarily_unavailable(self):
        self.assertEqual(
            _provider_error_category(_UPSTREAM_503),
            "PROVIDER_TEMPORARILY_UNAVAILABLE",
        )


class FrontendMessageTests(unittest.TestCase):
    """script.js providerMessage() maps the new category."""

    def test_provider_message_maps_rate_limited(self):
        js_path = Path(__file__).resolve().parent.parent / "frontend" / "script.js"
        source = js_path.read_text(encoding="utf-8")
        self.assertIn("provider_rate_limited", source)
        self.assertIn("Rate limit reached", source)


if __name__ == "__main__":
    unittest.main()

