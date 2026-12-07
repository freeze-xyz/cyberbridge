"""Phase 9B: controlled website assessment, OWASP Top 10:2025 classification, scoring and reassessment."""
import ast
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cyberbridge.platform.http import dispatch
from cyberbridge.platform.service import Platform
from cyberbridge.platform.sqlite_store import SQLiteStore
from cyberbridge.services import web_assessment
from cyberbridge.services.web_assessment import OWASP_2025, RULES, compare, evaluate
from cyberbridge.services.website_lab import WebsiteLab, summarize
from test_platform import business
ROOT = Path(__file__).resolve().parent.parent
def cert_time(delta: timedelta) -> str:
    return (datetime.now(UTC) + delta).strftime("%b %d %H:%M:%S %Y GMT")
def https(headers=None, **details):
    return (200, {key.lower(): value for key, value in (headers or {}).items()},
            {"notAfter": cert_time(timedelta(days=90)), "tls_version": "TLSv1.3", "cipher_name": "TLS_AES_256_GCM_SHA384"} | details)
SECURE_HEADERS = {"Strict-Transport-Security": ["max-age=31536000"], "Content-Security-Policy": ["default-src 'self'; frame-ancestors 'none'"],
                  "X-Content-Type-Options": ["nosniff"], "Referrer-Policy": ["no-referrer"]}
GOOD_REDIRECT = (308, {"location": ["https://127.0.0.1:1/after"]}, {})
def rows(result):
    return {row["check"]: row for row in result}
class ObservationTests(unittest.TestCase):
    def test_every_produced_check_has_a_classification_rule(self):
        produced = {row["check"] for row in summarize("after", 1, GOOD_REDIRECT, https(SECURE_HEADERS))}
        self.assertEqual(produced, set(RULES))
        self.assertTrue(all(set(rule.owasp) <= set(OWASP_2025) for rule in RULES.values()))
    def test_certificate_validity_and_expiration_states(self):
        expired = rows(summarize("after", 1, GOOD_REDIRECT, https(SECURE_HEADERS, notAfter=cert_time(timedelta(days=-2)))))
        self.assertEqual("attention", expired["TLS certificate expiry"]["state"])
        self.assertTrue(expired["TLS certificate expiry"]["observation"].startswith("Expired"))
        soon = rows(summarize("after", 1, GOOD_REDIRECT, https(SECURE_HEADERS, notAfter=cert_time(timedelta(days=5)))))
        self.assertEqual("attention", soon["TLS certificate expiry"]["state"])
        self.assertIn("full days remaining", soon["TLS certificate expiry"]["observation"])
        valid = rows(summarize("after", 1, GOOD_REDIRECT, https(SECURE_HEADERS)))
        self.assertEqual("observed", valid["TLS certificate expiry"]["state"])
        failed = rows(summarize("after", 1, GOOD_REDIRECT, None, tls_error=True))
        self.assertEqual("attention", failed["TLS certificate validation"]["state"])
    def test_tls_protocol_assessment(self):
        for version, cipher, state in (("TLSv1.3", "TLS_AES_128_GCM_SHA256", "observed"),
                                       ("TLSv1.2", "ECDHE-RSA-AES128-GCM-SHA256", "observed"),
                                       ("TLSv1.2", "AES128-SHA", "attention"), ("TLSv1.1", "ECDHE-RSA-AES128-GCM-SHA256", "attention"),
                                       ("", "", "unknown")):
            with self.subTest(version=version, cipher=cipher):
                result = rows(summarize("after", 1, GOOD_REDIRECT, https(SECURE_HEADERS, tls_version=version, cipher_name=cipher)))
                self.assertEqual(state, result["TLS protocol"]["state"])
    def test_information_disclosure_indicators_discard_header_values(self):
        exposed = https({"Server": ["Apache/2.4.1"], "X-Debug-Token": ["secret-token-value"],
                         "Via": ["1.1 10.0.4.12"], "Access-Control-Allow-Origin": ["*"],
                         "Access-Control-Allow-Credentials": ["true"]} | SECURE_HEADERS)
        result = rows(summarize("after", 1, GOOD_REDIRECT, exposed))
        for check in ("Visible version information", "Debug or diagnostic headers", "Internal address disclosure",
                      "Cross-origin credential policy"):
            self.assertEqual("attention", result[check]["state"], check)
        text = repr(result)
        for value in ("secret-token-value", "10.0.4.12", "Apache/2.4.1"):
            self.assertNotIn(value, text, "header values never leave the probe")
        wildcard_only = rows(summarize("after", 1, GOOD_REDIRECT, https({"Access-Control-Allow-Origin": ["*"]} | SECURE_HEADERS)))
        self.assertEqual("observed", wildcard_only["Cross-origin credential policy"]["state"])
    def test_real_loopback_fixture_shows_new_indicators_before_and_not_after(self):
        with WebsiteLab() as lab:
            before, after = rows(lab.check("before")), rows(lab.check("after"))
        self.assertIn(before["TLS protocol"]["state"], ("observed",))
        for check in ("Debug or diagnostic headers", "Cross-origin credential policy", "Visible version information"):
            self.assertEqual("attention", before[check]["state"], check)
            self.assertEqual("observed", after[check]["state"], check)
class ScoringTests(unittest.TestCase):
    def test_only_observed_attention_raises_the_score_and_unknown_lowers_confidence(self):
        clean = evaluate(summarize("after", 1, GOOD_REDIRECT, https(SECURE_HEADERS)), {})
        self.assertEqual((0, "low", "indicative"), (clean["score"], clean["band"], clean["confidence"]))
        self.assertEqual([], clean["findings"])
        unavailable = evaluate(summarize("after", 1, None, None), {})
        self.assertEqual(0, unavailable["score"], "missing evidence is never scored as a weakness")
        self.assertEqual(("unknown", "none"), (unavailable["band"], unavailable["confidence"]))
        partial = evaluate(summarize("after", 1, None, https({})), {})
        self.assertEqual("limited", partial["confidence"])
        self.assertTrue(all(item["provenance"] == "observed" for item in partial["findings"]))
        self.assertGreater(partial["score"], 0)
    def test_expired_certificate_is_high_severity(self):
        result = evaluate(summarize("after", 1, GOOD_REDIRECT, https(SECURE_HEADERS, notAfter=cert_time(timedelta(days=-1)))), {})
        expiry = next(item for item in result["findings"] if item["check"] == "TLS certificate expiry")
        self.assertEqual("high", expiry["severity"])
    def test_classification_never_claims_full_owasp_coverage(self):
        result = evaluate(summarize("before", 1, (200, {}, {}), https({"X-Debug-Token": ["x"]})), {})
        self.assertTrue(result["owasp"]["not_assessed"])
        for absent in ("A03", "A05", "A06", "A08", "A09"):
            self.assertIn(absent, result["owasp"]["not_assessed"])
        self.assertIn("not a penetration test", result["statement"])
        self.assertIn("does not cover every OWASP Top 10:2025 category", result["statement"])
    def test_business_context_tailors_priority_and_remediation_without_changing_score(self):
        checks = summarize("before", 1, (200, {}, {}), https({}))
        plain = evaluate(checks, {"sector": "Retail"})
        clinic = evaluate(checks, {"sector": "Healthcare and wellness", "essential": True})
        self.assertEqual(plain["score"], clinic["score"])
        hsts_plain = next(item for item in plain["findings"] if item["check"] == "HSTS")
        hsts_clinic = next(item for item in clinic["findings"] if item["check"] == "HSTS")
        self.assertEqual(("medium", "high"), (hsts_plain["priority"], hsts_clinic["priority"]))
        self.assertIn("essential", hsts_clinic["remediation"])
        self.assertIn("sensitive personal details", hsts_clinic["remediation"])
        self.assertEqual("high", clinic["findings"][0]["priority"])
    def test_reassessment_measures_resolved_persisting_and_new(self):
        before = evaluate(summarize("before", 1, (200, {}, {}), https({"Server": ["x/1.0"]})), {})
        after = evaluate(summarize("after", 1, GOOD_REDIRECT, https(SECURE_HEADERS | {"X-Debug-Token": ["x"]})), {})
        delta = compare(before, after)
        self.assertIn("HSTS", delta["resolved"])
        self.assertIn("HTTP to HTTPS", delta["resolved"])
        self.assertEqual(["Debug or diagnostic headers"], delta["new"])
        self.assertLess(delta["score_change"], 0)
    def test_assessment_module_has_no_network_capability(self):
        tree = ast.parse((ROOT / "backend" / "cyberbridge" / "services" / "web_assessment.py").read_text(encoding="utf-8"))
        imported = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))
                    for alias in node.names} | {node.module.split(".")[0] for node in ast.walk(tree)
                                                if isinstance(node, ast.ImportFrom) and node.module}
        self.assertFalse(imported & {"socket", "http", "urllib", "ssl", "requests", "subprocess", "boto3"})
class WorkspaceIntegrationTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = SQLiteStore(Path(folder.name) / "web.sqlite3")
        self.actor, self.other = "dev-web-one", "dev-web-two"
        Platform(self.store).onboard(self.actor, business("Fictional Melati"))
        Platform(self.store).onboard(self.other, business("Fictional Sena"))
    def run_check(self, platform, profile, token, actor=None):
        result = dispatch(platform, actor or self.actor, "POST", "/api/secure/website",
                          {"request_id": token * 32, "profile": profile, "authorized": True})
        self.assertEqual(200, result.status, result.data)
        return result.data["secure"]["website_assessment"]
    def test_before_after_reassessment_is_scoped_observed_and_creates_no_findings(self):
        with WebsiteLab() as lab:
            platform = Platform(self.store, website_lab=lab)
            first = self.run_check(platform, "before", "a")
            second = self.run_check(platform, "after", "b")
        self.assertIsNone(first["comparison"])
        self.assertGreater(first["score"], second["score"])
        self.assertEqual("observed", first["findings"][0]["provenance"])
        self.assertIn("Cross-origin credential policy", second["comparison"]["resolved"])
        self.assertEqual([], second["comparison"]["new"])
        self.assertLess(second["comparison"]["score_change"], 0)
        workspace = dispatch(platform, self.actor, "GET", "/api/workspace").data["workspace"]
        self.assertEqual([], workspace["findings"], "controlled observations never become business findings")
        self.assertIsNone(dispatch(platform, self.other, "GET", "/api/secure").data["secure"]["website_assessment"])
    def test_self_reported_answer_is_shown_separately_and_flags_a_difference(self):
        platform = Platform(self.store)
        questions = dispatch(platform, self.actor, "GET", "/api/secure").data["secure"]["questionnaire"]["questions"]
        answers = {item["key"]: "yes" for item in questions}
        dispatch(platform, self.actor, "POST", "/api/secure/assessments", {"request_id": "c" * 32, "answers": answers})
        with WebsiteLab() as lab:
            result = self.run_check(Platform(self.store, website_lab=lab), "before", "d")
        self.assertIn("website", answers, "the fixture business declares a website")
        self.assertEqual("self_reported", result["self_reported"]["provenance"])
        self.assertTrue(result["self_reported"]["differs"])
        self.assertIn("kept separate", result["self_reported"]["note"])
        self.assertTrue(all(item["provenance"] == "observed" for item in result["findings"]))
    def test_user_supplied_targets_never_reach_the_probe(self):
        class Forbidden:
            def check(self, mode):
                raise AssertionError("transport reached")
        platform = Platform(self.store, website_lab=Forbidden())
        for payload in ({"profile": "https://example.invalid/"}, {"profile": "before", "url": "http://169.254.169.254/"},
                        {"profile": "before", "host": "10.0.0.1"}, {"profile": "../before"}):
            body = {"request_id": "e" * 32, "authorized": True} | payload
            self.assertEqual(400, dispatch(platform, self.actor, "POST", "/api/secure/website", body).status, payload)
        self.assertEqual(404, dispatch(Platform(self.store), self.actor, "POST", "/api/secure/website",
                                       {"request_id": "f" * 32, "profile": "before", "authorized": True}).status,
                         "the probe is unavailable outside the development server")
if __name__ == "__main__":
    unittest.main()
