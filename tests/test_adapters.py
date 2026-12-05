import io
import json
import traceback
import unittest
from contextlib import redirect_stderr, redirect_stdout

from cyberbridge.ai.providers import AIProviderError, AdviceRequest, select_provider
from cyberbridge.config import ConfigurationError, PRIMARY_REGION, ProviderName, Settings
from cyberbridge.handler import lambda_handler

HAIKU_PROFILE = "global.anthropic.claude-haiku-4-5-20251001-v1:0"


class FakeBedrockClient:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def converse(self, **arguments):
        self.calls.append(arguments)
        return self.response


class ConfigurationAndProviderTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings.from_environment({
            "CB_AI_PROVIDER": "bedrock",
            "CB_BEDROCK_REGION": "ap-southeast-5",
            "CB_BEDROCK_MODEL_ID": HAIKU_PROFILE,
        })

    def test_mock_is_default_and_does_not_echo_or_call_bedrock(self):
        settings = Settings.from_environment({})
        self.assertEqual(ProviderName.MOCK, settings.ai_provider)
        self.assertEqual(PRIMARY_REGION, settings.bedrock_region)
        client = FakeBedrockClient({})
        provider = select_provider(settings, bedrock_client=client)
        request = AdviceRequest("Private sample text")
        first = provider.advise(request)
        self.assertEqual(first, provider.advise(AdviceRequest("Another sample")))
        self.assertTrue(first.simulated)
        self.assertNotIn("Private sample text", first.text)
        self.assertNotIn("Private sample text", repr(request))
        self.assertNotIn(first.text, repr(first))
        self.assertEqual([], client.calls)

    def test_invalid_config_fails_without_exposing_values_or_falling_back(self):
        for environment in (
            {"CB_AI_PROVIDER": "sensitive-value"},
            {"CB_BEDROCK_REGION": "sensitive-value"},
            {"CB_AI_PROVIDER": "bedrock"},
            {"CB_AI_PROVIDER": "bedrock", "CB_BEDROCK_MODEL_ID": "bad model"},
        ):
            with self.subTest(keys=tuple(environment)), self.assertRaises(ConfigurationError) as error:
                Settings.from_environment(environment)
            self.assertNotIn("sensitive-value", str(error.exception))
        with self.assertRaisesRegex(ConfigurationError, "runtime client"):
            select_provider(self.settings)

    def test_advice_request_validates_content_and_token_bounds(self):
        for prompt, max_tokens in (("", 100), ("a\x00", 100), ("a" * 8_001, 100), ("test", False), ("test", 1_025)):
            with self.assertRaises(ValueError):
                AdviceRequest(prompt, max_tokens)

    def test_bedrock_converse_uses_configured_profile_with_fake_client(self):
        client = FakeBedrockClient({
            "stopReason": "end_turn",
            "output": {"message": {"role": "assistant", "content": [{"text": "First"}, {"text": "Second"}]}},
        })
        provider = select_provider(self.settings, bedrock_client=client)
        advice = provider.advise(AdviceRequest("Give sample advice", max_tokens=128))
        self.assertEqual([{
            "modelId": HAIKU_PROFILE,
            "messages": [{"role": "user", "content": [{"text": "Give sample advice"}]}],
            "inferenceConfig": {"maxTokens": 128},
        }], client.calls)
        self.assertFalse(advice.simulated)
        self.assertEqual(HAIKU_PROFILE, advice.model_id)
        self.assertEqual("First\nSecond", advice.text)

    def test_bedrock_rejects_malformed_truncated_or_filtered_output(self):
        message = {"message": {"role": "assistant", "content": [{"text": "Sensitive sample"}]}}
        for response in (
            {},
            {"stopReason": "max_tokens", "output": message},
            {"stopReason": "guardrail_intervened", "output": message},
            {"stopReason": "end_turn", "output": {}},
            {"stopReason": "end_turn", "output": {"message": {"role": "assistant", "content": []}}},
        ):
            with self.subTest(keys=tuple(response)), self.assertRaises(AIProviderError) as error:
                provider = select_provider(self.settings, bedrock_client=FakeBedrockClient(response))
                provider.advise(AdviceRequest("Sample"))
            self.assertNotIn("Sensitive sample", str(error.exception))

    def test_bedrock_sanitizes_transport_failures(self):
        class FailedClient:
            def converse(self, **arguments):
                raise RuntimeError("Sensitive upstream error")

        provider = select_provider(self.settings, bedrock_client=FailedClient())
        try:
            provider.advise(AdviceRequest("Sample"))
        except AIProviderError as error:
            rendered = "".join(traceback.format_exception(error))
            self.assertNotIn("Sensitive upstream error", rendered)
            self.assertIn("Bedrock request failed", rendered)
        else:
            self.fail("Expected a sanitized provider error")


class HandlerTests(unittest.TestCase):
    def test_health_returns_only_status_and_does_not_log_event(self):
        event = {"version": "2.0", "routeKey": "GET /health", "headers": {"authorization": "Sensitive sample"}}
        with redirect_stdout(io.StringIO()) as stdout, redirect_stderr(io.StringIO()) as stderr:
            response = lambda_handler(event, None)
        self.assertEqual(200, response["statusCode"])
        self.assertEqual({"status": "ok"}, json.loads(response["body"]))
        self.assertEqual("no-store", response["headers"]["cache-control"])
        self.assertEqual("", stdout.getvalue() + stderr.getvalue())

    def test_unsupported_events_get_generic_404(self):
        for event in (None, {"routeKey": "GET /health"}, {"version": "2.0", "routeKey": "POST /run"}):
            response = lambda_handler(event, None)
            self.assertEqual(404, response["statusCode"])
            self.assertEqual({"status": "not_found"}, json.loads(response["body"]))
