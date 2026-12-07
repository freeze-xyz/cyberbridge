"""Final release verification: route security, production adapter, fuzzing, read-only guarantees, ledger
concurrency, contract shapes, rollback to the live release and the offline AI evaluation gate."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from uuid import uuid4
from cyberbridge.ai.pilot import MODEL, Pilot, PilotSettings
from cyberbridge.ai.providers import Advice, Usage
from cyberbridge.platform.dynamo_store import DynamoStore
from cyberbridge.platform.http import dispatch
from cyberbridge.platform.lambda_api import lambda_handler
from cyberbridge.platform.service import Platform
from cyberbridge.platform.sqlite_store import SQLiteStore
import test_rollback_compat
from test_phase4_workflows import case
from test_phase9d_integration import AI_REPLIES
from test_phase6_beta import CONFIG, rest
from test_platform import business
from test_production import FakeDynamo
ROOT = Path(__file__).resolve().parent.parent
LIVE_RELEASE = "7afc52c"  # Currently deployed backend; the rollback target for the next release.
ROUTES = [("GET", "/api/workspace"), ("GET", "/api/setup"), ("POST", "/api/onboarding"), ("POST", "/api/assets"),
          ("GET", "/api/secure"), ("POST", "/api/secure/assessments"), ("GET", "/api/verify"), ("GET", "/api/recover"),
          ("POST", "/api/recover/incidents"), ("GET", "/api/assistant"), ("POST", "/api/assistant"), ("GET", "/api/ai"),
          ("POST", "/api/ai/explain"), ("POST", "/api/ai/scenario"), ("POST", "/api/receptionist"), ("GET", "/api/knowledge"),
          ("GET", "/api/knowledge/mfa-basics"), ("POST", "/api/knowledge/search"), ("GET", "/api/reports/summary"),
          ("POST", "/api/reports/summary")]
class Base(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = SQLiteStore(Path(folder.name) / "release.sqlite3")
        self.platform = Platform(self.store)
        self.actor = "dev-release-one"
        self.platform.onboard(self.actor, business("Fictional Melati"))
class RouteSecurityTests(Base):
    def test_every_route_requires_sign_in_before_any_work(self):
        with patch.object(Platform, "scope", side_effect=AssertionError("reached business logic")):
            for method, path in ROUTES:
                self.assertEqual(401, dispatch(self.platform, None, method, path, {}).status, path)
    def test_production_adapter_serves_new_routes_only_with_valid_claims(self):
        dynamo = Platform(DynamoStore(FakeDynamo(), "t"))
        with patch.dict(os.environ, CONFIG, clear=True), patch("cyberbridge.platform.lambda_api._production_platform", return_value=dynamo):
            self.assertEqual(200, lambda_handler(rest("POST", "/api/onboarding", business()), None)["statusCode"])
            for method, path, body in (("POST", "/api/receptionist", {"message": "Is this invoice a scam?"}),
                                       ("GET", "/api/knowledge", None), ("POST", "/api/knowledge/search", {"query": "backup"}),
                                       ("GET", "/api/reports/summary", None), ("POST", "/api/ai/explain", {"module": "recover"})):
                response = lambda_handler(rest(method, path, body), None)
                self.assertEqual(200, response["statusCode"], (path, response["body"][:200]))
                self.assertEqual("no-store", response["headers"]["cache-control"])
                unsigned = rest(method, path, body)
                unsigned["requestContext"]["authorizer"]["claims"] = {}
                self.assertEqual(401, lambda_handler(unsigned, None)["statusCode"], path)
            oversized = {**rest("POST", "/api/receptionist"), "body": json.dumps({"message": "x" * 40_000})}
            self.assertEqual(413, lambda_handler(oversized, None)["statusCode"])
    def test_malformed_bodies_never_cause_server_errors(self):
        bodies = [None, {}, {"x": 1}, {"message": None}, {"message": ["a"]}, {"message": {"a": 1}}, {"message": "a" * 5000},
                  {"query": 1}, {"query": "a", "module": ["secure"]}, {"module": "secure", "extra": True}, {"locale": 7},
                  {"scenario": "../../etc", "mode": "rule_based"}, {"scenario": "secure", "mode": "live_synthetic"},
                  {"message": "\ud800"}, {"message": "ok", "locale": None}]
        for method, path in ROUTES:
            if method != "POST":
                continue
            for body in bodies:
                status = dispatch(self.platform, self.actor, method, path, body).status
                self.assertLess(status, 500, (path, body))
    def test_unexpected_exceptions_return_a_sanitized_500(self):
        with patch.dict(os.environ, CONFIG, clear=True), patch("cyberbridge.platform.lambda_api._production_platform") as factory:
            factory.return_value.reports.summary.side_effect = RuntimeError("secret internal detail /var/task")
            factory.return_value.scope.return_value = None
            response = lambda_handler(rest("GET", "/api/reports/summary"), None)
        self.assertEqual(500, response["statusCode"])
        self.assertNotIn("secret internal detail", response["body"])
        self.assertNotIn("Traceback", response["body"])
class ReadOnlyAndConcurrencyTests(Base):
    def revision(self):
        return self.store.load(self.platform.scope(self.actor)).revision
    def test_phase10_routes_do_not_write_business_state(self):
        before = self.revision()
        for method, path, body in (("POST", "/api/receptionist", {"message": "We already paid a scammer"}),
                                   ("GET", "/api/knowledge", None), ("POST", "/api/knowledge/search", {"query": "phishing"}),
                                   ("GET", "/api/reports/summary", None), ("POST", "/api/ai/explain", {"module": "secure"}),
                                   ("POST", "/api/ai/scenario", {"scenario": "account_exposure", "mode": "rule_based"})):
            self.assertEqual(200, dispatch(self.platform, self.actor, method, path, body).status, path)
        self.assertEqual(before, self.revision())
    def test_concurrent_live_attempts_never_exceed_the_cap(self):
        calls, lock = [], threading.Lock()
        class Model:
            def advise(self, request):
                with lock:
                    calls.append(1)
                return Advice(json.dumps(AI_REPLIES["recover"]), MODEL, simulated=False, usage=Usage(400, 300))
        pilot = Pilot(PilotSettings(model=MODEL, max_output=512, requests=5), self.store, lambda: Model())
        platform = Platform(self.store, pilot=pilot)
        def attempt(_):
            return dispatch(platform, self.actor, "POST", "/api/ai/scenario", {"scenario": "account_exposure", "mode": "live_synthetic",
                                                                               "request_id": uuid4().hex, "approved": True})
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(attempt, range(16)))
        statuses = [result.data["ai"]["status"] for result in results if result.status == 200]
        self.assertEqual(5, len(calls), "exactly the cap reaches the model under contention")
        self.assertEqual(5, statuses.count("requires_review"))
        self.assertTrue(all(result.status in (200, 409) for result in results))
        summary = pilot.summary(self.platform.scope(self.actor))
        self.assertEqual((5, 0), (summary["attempts_used"], summary["attempts_remaining"]))
class ContractTests(Base):
    """Shapes published in docs/api-contract.md. Additive fields are allowed; documented keys must stay."""
    def test_documented_keys_are_present(self):
        self.platform.response.report_incident(self.actor, case())
        shapes = {
            ("POST", "/api/receptionist", json.dumps({"message": "phishing email"})):
                {"route", "urgent", "signals", "emergency", "reply", "next", "articles", "topics", "workspace", "provenance", "stored"},
            ("GET", "/api/knowledge", None): {"articles"},
            ("GET", "/api/knowledge/mfa-basics", None): {"article"},
            ("POST", "/api/knowledge/search", json.dumps({"query": "backup"})): {"articles"},
            ("POST", "/api/ai/explain", json.dumps({"module": "recover"})):
                {"status", "provenance", "reason", "sections", "module", "verification_status", "requires_review", "emergency",
                 "policy", "articles", "connections", "priorities"},
            ("GET", "/api/reports/summary", None):
                {"report", "summary", "priorities", "connections", "secure", "improvements", "website", "verify", "recover", "articles"},
        }
        for (method, path, body), keys in shapes.items():
            data = dispatch(self.platform, self.actor, method, path, json.loads(body) if body else None).data
            self.assertLessEqual(keys, set(data), path)
        contract = (ROOT / "docs" / "api-contract.md").read_text(encoding="utf-8")
        for path in ("/api/receptionist", "/api/knowledge/search", "/api/reports/summary", "/api/ai/explain"):
            self.assertIn(path, contract)
        article = dispatch(self.platform, self.actor, "GET", "/api/knowledge/mfa-basics").data["article"]
        self.assertEqual({"id", "module", "title", "summary", "urgent", "steps", "codes", "references"}, set(article))
@unittest.skipUnless(test_rollback_compat.git_available(), "Needs git history")
class RollbackToLiveReleaseTests(test_rollback_compat.DeployedReleaseRoundTripTests):
    """Run the rollback round trip against the release that is live now, so this release can be rolled back."""
    @classmethod
    def setUpClass(cls):
        probe = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{LIVE_RELEASE}^{{commit}}"], capture_output=True)
        if probe.returncode:
            raise unittest.SkipTest(f"{LIVE_RELEASE} not in history")
        with patch.object(test_rollback_compat, "DEPLOYED", LIVE_RELEASE):
            super().setUpClass()
    def test_unfixed_inline_format_is_what_breaks_phase6(self):
        self.skipTest("Only meaningful against Phase 6")
class EvaluationGateTests(unittest.TestCase):
    def test_offline_ai_evaluation_meets_thresholds(self):
        result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / "evaluate-ai.py"), "--json"],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(0, result.returncode, result.stdout[-2000:] + result.stderr[-1000:])
        report = json.loads(result.stdout)
        self.assertEqual([], report["missed"])
        self.assertGreaterEqual(report["metrics"]["cases"]["receptionist"], 25)
if __name__ == "__main__":
    unittest.main()
