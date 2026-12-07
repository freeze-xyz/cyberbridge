"""Guest access without sign-in: isolation, expiry, abuse limits and Bedrock caps through the production adapter."""
import json
import os
import re
import unittest
from unittest.mock import patch
from uuid import uuid4
from cyberbridge.ai.pilot import MODEL, Pilot, PilotSettings
from cyberbridge.ai.providers import Advice, Usage
from cyberbridge.platform import guest
from cyberbridge.platform.dynamo_store import DynamoStore
from cyberbridge.platform.lambda_api import lambda_handler
from cyberbridge.platform.service import Platform
from test_phase6_beta import CONFIG, rest
from test_phase9d_integration import AI_REPLIES
from test_platform import business
from test_production import FakeDynamo
GUEST_CONFIG = CONFIG | {"CB_GUEST_ACCESS": "true", "CB_GUEST_SESSIONS_PER_HOUR": "5"}
def guest_event(method, path, body=None, token=None, **extra):
    headers = {"Content-Type": "application/json"} | ({guest.HEADER: token} if token else {})
    event = {"resource": "/api/guest/{proxy+}", "path": path, "httpMethod": method, "headers": headers,
             "requestContext": {"resourcePath": "/api/guest/{proxy+}", "stage": "prod"},
             "body": None if body is None else json.dumps(body), "isBase64Encoded": False}
    event.update(extra)
    return event
class GuestTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeDynamo()
        self.platform = Platform(DynamoStore(self.client, "synthetic-table"))
    def call(self, event, config=GUEST_CONFIG, platform=None):
        with patch.dict(os.environ, config, clear=True), \
             patch("cyberbridge.platform.lambda_api._production_platform", return_value=platform or self.platform):
            response = lambda_handler(event, None)
        return response["statusCode"], json.loads(response["body"])
    def start(self):
        status, body = self.call(guest_event("POST", "/api/guest/session", {}))
        self.assertEqual(200, status, body)
        return body["token"]
    def test_guest_gets_an_isolated_workspace_without_sign_in(self):
        token = self.start()
        self.assertRegex(token, r"^[A-Za-z0-9_-]{43}$")
        self.assertEqual((200, {"authenticated": True, "development": False, "guest": True}),
                         self.call(guest_event("GET", "/api/guest/session", token=token)))
        status, data = self.call(guest_event("GET", "/api/guest/workspace", token=token))
        self.assertEqual(200, status)
        self.assertEqual("Guest demo business", data["workspace"]["profile"]["display_name"])
        stored = json.dumps([[list(key), value] for key, value in self.client.items.items() if key[0].startswith("GUEST#")])
        self.assertNotIn(token, stored, "only the token hash is stored")
        self.assertIn(guest.token_hash(token), stored)
    def test_every_service_works_for_a_guest(self):
        token = self.start()
        for method, path, body in (("GET", "/api/guest/secure", None), ("GET", "/api/guest/verify", None), ("GET", "/api/guest/recover", None),
                                   ("GET", "/api/guest/assistant", None), ("GET", "/api/guest/ai", None),
                                   ("POST", "/api/guest/receptionist", {"message": "We already paid a scammer"}),
                                   ("GET", "/api/guest/knowledge", None), ("POST", "/api/guest/knowledge/search", {"query": "backup"}),
                                   ("GET", "/api/guest/reports/summary", None), ("POST", "/api/guest/ai/explain", {"module": "secure"}),
                                   ("POST", "/api/guest/ai/scenario", {"scenario": "account_exposure", "mode": "rule_based"})):
            with self.subTest(path=path):
                self.assertEqual(200, self.call(guest_event(method, path, body, token=token))[0])
        questions = self.call(guest_event("GET", "/api/guest/secure", token=token))[1]["secure"]["questionnaire"]["questions"]
        saved = self.call(guest_event("POST", "/api/guest/secure/assessments", {"request_id": uuid4().hex,
                                       "answers": {q["key"]: "no" if q["key"] == "mfa" else "yes" for q in questions}}, token=token))
        self.assertEqual(200, saved[0])
        self.assertTrue(saved[1]["secure"]["issues"])
    def test_two_guests_are_isolated_and_cannot_reach_member_records(self):
        first, second = self.start(), self.start()
        self.call(guest_event("POST", "/api/guest/assets", {"request_id": uuid4().hex, "label": "First guest laptop", "kind": "device"}, token=first))
        one = self.call(guest_event("GET", "/api/guest/workspace", token=first))[1]["workspace"]
        two = self.call(guest_event("GET", "/api/guest/workspace", token=second))[1]["workspace"]
        self.assertNotEqual(one["profile"]["business_id"], two["profile"]["business_id"])
        self.assertNotIn("First guest laptop", json.dumps(two))
        private = next(asset["record_id"] for asset in one["assets"] if asset["label"] == "First guest laptop")
        self.assertIn(self.call(guest_event("DELETE", f"/api/guest/assets/{private}", {}, token=second))[0], (200, 404))
        self.assertIn("First guest laptop", json.dumps(self.call(guest_event("GET", "/api/guest/workspace", token=first))[1]))
        # A signed-in member's workspace is unreachable from any guest.
        with patch.dict(os.environ, GUEST_CONFIG, clear=True), \
             patch("cyberbridge.platform.lambda_api._production_platform", return_value=self.platform):
            lambda_handler(rest("POST", "/api/onboarding", business("Fictional Member Co")), None)
        for token in (first, second):
            self.assertNotIn("Fictional Member Co", json.dumps(self.call(guest_event("GET", "/api/guest/reports/summary", token=token))[1]))
        # A guest who knows a member's record ID still cannot change or remove it.
        member_asset = {"request_id": uuid4().hex, "label": "Member office router", "kind": "device"}
        member = self.call(rest("POST", "/api/assets", member_asset))[1]["workspace"]
        member_id = next(asset["record_id"] for asset in member["assets"] if asset["label"] == "Member office router")
        self.assertIn(self.call(guest_event("DELETE", f"/api/guest/assets/{member_id}", {}, token=first))[0], (200, 404))
        self.assertIn(self.call(guest_event("PUT", f"/api/guest/assets/{member_id}", member_asset | {"label": "Hijacked"}, token=first))[0], (400, 404, 405))
        after = json.dumps(self.call(rest("GET", "/api/workspace"))[1])
        self.assertIn("Member office router", after)
        self.assertNotIn("Hijacked", after)
        self.assertNotIn("Member office router", json.dumps(self.call(guest_event("GET", "/api/guest/workspace", token=first))[1]))
        actors = [item["actor"]["S"] for key, item in self.client.items.items() if key[0].startswith("GUEST#")]
        self.assertTrue(all(re.fullmatch(r"guest-[0-9a-f]{32}", actor) for actor in actors))
    def test_bad_missing_or_expired_tokens_are_refused(self):
        token = self.start()
        for bad in (None, "", "x" * 43, token[:-1], token + "A", "../../etc"):
            with self.subTest(bad=bad):
                self.assertEqual(401, self.call(guest_event("GET", "/api/guest/workspace", token=bad))[0])
        with patch("cyberbridge.platform.guest.time.time", return_value=10**10):
            self.assertEqual(401, self.call(guest_event("GET", "/api/guest/workspace", token=token))[0])
        # A guest token never works on the Cognito routes, and a Cognito event cannot use guest paths.
        cognito = rest("GET", "/api/workspace")
        cognito["requestContext"]["authorizer"]["claims"] = {}
        cognito["headers"][guest.HEADER] = token
        self.assertEqual(401, self.call(cognito)[0])
        self.assertEqual(404, self.call(rest("GET", "/api/guest/workspace"))[0])
    def test_guest_paths_cannot_reach_development_routes_and_disabled_means_404(self):
        token = self.start()
        for path in ("/api/guest/dev/sign-in", "/api/guest/guest/session", "/api/guest/dev/session"):
            self.assertEqual(404, self.call(guest_event("POST", path, {}, token=token))[0])
        disabled = CONFIG | {"CB_GUEST_ACCESS": "false"}
        self.assertEqual(404, self.call(guest_event("POST", "/api/guest/session", {}), config=disabled)[0])
        self.assertEqual(404, self.call(guest_event("POST", "/api/guest/session", {}), config=CONFIG)[0])
    def test_hourly_session_limit_and_body_limits(self):
        for _ in range(5):
            self.start()
        status, body = self.call(guest_event("POST", "/api/guest/session", {}))
        self.assertEqual(429, status)
        self.assertIn("busy", body["error"])
        token = None
        with patch("cyberbridge.platform.guest.time.time", return_value=__import__("time").time() + 3600):
            status, body = self.call(guest_event("POST", "/api/guest/session", {}))
            self.assertEqual(200, status, "a new hour opens a new window")
            token = body["token"]
        huge = guest_event("POST", "/api/guest/receptionist", token=token)
        huge["body"] = json.dumps({"message": "x" * 40_000})
        self.assertEqual(413, self.call(huge)[0])
        no_type = guest_event("POST", "/api/guest/receptionist", {"message": "hi"}, token=token)
        no_type["headers"] = {guest.HEADER: token}
        self.assertEqual(415, self.call(no_type)[0], "a body without content-type is 415, not 500")
class GuestBedrockTests(unittest.TestCase):
    def test_per_workspace_and_global_caps_apply_to_guests(self):
        client = FakeDynamo()
        store = DynamoStore(client, "synthetic-table")
        calls = []
        class Model:
            def advise(self, request):
                calls.append(1)
                return Advice(json.dumps(AI_REPLIES["recover"]), MODEL, simulated=False, usage=Usage(400, 300))
        pilot = Pilot(PilotSettings(model=MODEL, max_output=512, requests=5, budget=1_000_000, per_workspace=2), store, lambda: Model())
        platform = Platform(store, pilot=pilot)
        def event(method, path, body=None, token=None):
            return guest_event(method, path, body, token=token)
        def call(evt):
            with patch.dict(os.environ, GUEST_CONFIG | {"CB_GUEST_SESSIONS_PER_HOUR": "50"}, clear=True), \
                 patch("cyberbridge.platform.lambda_api._production_platform", return_value=platform):
                response = lambda_handler(evt, None)
            return response["statusCode"], json.loads(response["body"])
        tokens = [call(event("POST", "/api/guest/session", {}))[1]["token"] for _ in range(3)]
        live = {"scenario": "account_exposure", "mode": "live_synthetic", "approved": True}
        results = []
        for token in tokens:
            for _ in range(3):
                results.append(call(event("POST", "/api/guest/ai/scenario", live | {"request_id": uuid4().hex}, token=token)))
        reasons = [body["ai"]["reason"] if body["ai"]["status"] == "rule_based" else "live" for status, body in results]
        self.assertEqual(["live", "live", "pilot_limit"] * 2 + ["live", "pilot_limit", "pilot_limit"], reasons,
                         "2 per workspace, then the global cap of 5 stops the third guest")
        self.assertEqual(5, len(calls))
        allowance = call(event("GET", "/api/guest/ai", token=tokens[0]))[1]["allowance"]
        self.assertEqual((0, 2, 0), (allowance["attempts_remaining"], allowance["workspace_limit"], allowance["workspace_remaining"]))
        no_consent = call(event("POST", "/api/guest/ai/scenario", live | {"request_id": uuid4().hex, "approved": False}, token=tokens[2]))
        self.assertEqual(400, no_consent[0], "consent is still required on every live attempt")
    def test_spending_cap_cannot_be_bypassed_with_new_guest_sessions(self):
        client = FakeDynamo()
        store = DynamoStore(client, "synthetic-table")
        calls = []
        class Model:
            def advise(self, request):
                calls.append(1)
                return Advice(json.dumps(AI_REPLIES["recover"]), MODEL, simulated=False, usage=Usage(400, 300))
        # Each attempt reserves its worst case, so a tiny USD budget allows very few attempts regardless of sessions.
        pilot = Pilot(PilotSettings(model=MODEL, max_output=512, requests=100, budget=10_000, per_workspace=3), store, lambda: Model())
        platform = Platform(store, pilot=pilot)
        def call(evt):
            with patch.dict(os.environ, GUEST_CONFIG | {"CB_GUEST_SESSIONS_PER_HOUR": "50"}, clear=True), \
                 patch("cyberbridge.platform.lambda_api._production_platform", return_value=platform):
                response = lambda_handler(evt, None)
            return response["statusCode"], json.loads(response["body"])
        live = {"scenario": "account_exposure", "mode": "live_synthetic", "approved": True}
        for _ in range(20):
            token = call(guest_event("POST", "/api/guest/session", {}))[1]["token"]
            call(guest_event("POST", "/api/guest/ai/scenario", live | {"request_id": uuid4().hex}, token=token))
        allowance = call(guest_event("GET", "/api/guest/ai", token=token))[1]["allowance"]
        self.assertLess(len(calls), 20, "the USD cap stops live calls across fresh guest sessions")
        self.assertLessEqual(allowance["reserved_micro_usd"], 10_000, "spend never exceeds the global budget")
        self.assertGreater(len(calls), 0)
        self.assertEqual(len(calls), allowance["attempts_used"], "refused attempts are never sent to the model")
    def test_per_workspace_setting_is_bounded_and_off_by_default(self):
        self.assertEqual(0, PilotSettings().per_workspace)
        for bad in (-1, 101, "2"):
            with self.assertRaises(Exception):
                PilotSettings(per_workspace=bad)
if __name__ == "__main__":
    unittest.main()
