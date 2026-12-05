from base64 import b64encode
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
import json
import unittest
from unittest.mock import patch

from PIL import Image, PngImagePlugin

from cyberbridge.ai.screenshot_adapter import parse, prepare, synthetic_fixture
from cyberbridge.core.models import Provenance, Severity
from cyberbridge.platform.http import HTTPError, dispatch, parse_body
from cyberbridge.platform.service import Platform
from cyberbridge.platform.sqlite_store import SQLiteStore
from cyberbridge.services import adaptive, captures
from cyberbridge.services.website_lab import WebsiteLab, expected_redirect, fixture_path, summarize
from test_platform import business


def image_bytes(self_contained=True):
    with Image.new("RGB", (360, 240), "#c2ded4") as image, BytesIO() as buffer:
        metadata = PngImagePlugin.PngInfo()
        if self_contained:
            metadata.add_text("Comment", "synthetic metadata marker")
        image.save(buffer, format="PNG", pnginfo=metadata)
        return buffer.getvalue()


class AssessmentTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.store = SQLiteStore(Path(scratch.name) / "secure.sqlite3")
        self.platform = Platform(self.store, image_store=self.store)
        self.alpha = "dev-meranti"
        self.beta = "dev-selat"
        self.platform.onboard(self.alpha, business() | {"cloud": "Google Drive"})
        data = business("No website") | {"platforms": [], "website": "", "email": "None"}
        self.platform.onboard(self.beta, data)

    def questionnaire(self, actor):
        return self.platform.secure.view(self.platform.current(actor))["questionnaire"]

    def assess(self, request_id, **custom):
        values = {item["key"]: custom.get(item["key"], "yes") for item in self.questionnaire(self.alpha)["questions"]}
        return dispatch(self.platform, self.alpha, "POST", "/api/secure/assessments", {
            "request_id": request_id * 32, "answers": values,
        })

    def test_adaptive_topics_follow_assets_and_phase_two_returns(self):
        self.assertEqual(8, len(self.questionnaire(self.alpha)["questions"]))
        self.assertEqual(6, len(self.questionnaire(self.beta)["questions"]))
        self.assertEqual(2, self.questionnaire(self.alpha)["version"])
        legacy = dispatch(self.platform, self.alpha, "POST", "/api/assessments", {"request_id": "1" * 32,
                          "answers": dict.fromkeys(("mfa", "shared_accounts", "access", "backups", "customer_data"), "yes")})
        self.assertEqual(200, legacy.status)

    def test_declared_platforms_add_topics_even_before_assets_are_registered(self):
        actor = "dev-declared"
        self.platform.onboard(actor, business("Declared platforms") | {
            "platforms": ["Website", "Cloud storage"], "website": "", "email": "None", "cloud": "Unsure", "assets": [],
        })
        questions = self.questionnaire(actor)["questions"]
        self.assertIn("website", [item["key"] for item in questions])
        self.assertIn("cloud_sharing", [item["key"] for item in questions])
        answer_values = {item["key"]: "not_applicable" for item in questions}
        result = dispatch(self.platform, actor, "POST", "/api/secure/assessments", {"request_id": "f" * 32, "answers": answer_values})
        self.assertEqual(200, result.status)

    def test_unknown_and_not_applicable_never_generate_a_finding(self):
        result = self.assess("1", mfa="unsure", backups="not_applicable")
        self.assertEqual(200, result.status)
        self.assertEqual([], result.data["workspace"]["findings"])
        self.assertEqual({"answered": 6, "total": 8, "unknown": 1, "not_applicable": 1}, result.data["workspace"]["coverage"])

    def test_context_priority_official_guidance_and_dependencies(self):
        profile = self.platform.current(self.alpha).profile
        self.platform.edit_asset(self.alpha, "onboard-email", {"label": "Google Workspace", "kind": "email_service",
                                                                "importance": "essential"})
        result = self.assess("1", mfa="no", cloud_sharing="no")
        self.assertEqual(200, result.status)
        workspace = self.platform.current(self.alpha)
        finding = next(item for item in workspace.findings if item.record_id == "adv-mfa")
        self.assertEqual((profile.business_id, "onboard-email", Provenance.SELF_REPORTED, Severity.HIGH),
                         (finding.business_id, finding.asset_id, finding.provenance, finding.severity))
        issue = next(item for item in result.data["secure"]["issues"] if item["key"] == "mfa")
        self.assertIn("essential", issue["reason"])
        self.assertIn("Individual employee accounts", issue["remediation"]["dependencies"])
        self.assertEqual(adaptive.GOOGLE_MFA, issue["remediation"]["references"][0]["url"])
        self.assertTrue(issue["remediation"]["confirm"])

    def test_reassessment_deduplicates_and_reopens_without_verifying(self):
        first = self.assess("1", mfa="no")
        retry = self.assess("1", mfa="no")
        self.assertEqual(first, retry)
        same_rule = self.assess("2", mfa="no")
        self.assertEqual(1, len(same_rule.data["workspace"]["findings"]))
        self.assertEqual(1, len(same_rule.data["workspace"]["actions"]))
        self.assertEqual(2, len(same_rule.data["workspace"]["assessments"]))
        next_review = self.assess("3", mfa="unsure")
        self.assertEqual("reassessment_required", next_review.data["secure"]["issues"][0]["status"])
        done = self.assess("4")
        self.assertEqual("user_reported_resolved", done.data["secure"]["issues"][0]["status"])
        self.assertEqual([], done.data["workspace"]["improvements"]["verified"])
        reopened = self.assess("5", mfa="no")
        self.assertEqual("reopened", reopened.data["secure"]["issues"][0]["status"])
        self.assertEqual("no", reopened.data["workspace"]["assessments"][0]["answers"]["mfa"])
        self.assertEqual(409, self.assess("5", mfa="yes").status)

    def test_manual_state_authorization_and_action_center_integration(self):
        self.assess("1", mfa="no")
        self.assertEqual(404, dispatch(self.platform, self.beta, "PATCH", "/api/secure/findings/adv-mfa", {"change": "work"}).status)
        self.assertEqual(400, dispatch(self.platform, self.alpha, "PATCH", "/api/secure/findings/adv-mfa",
                                       {"change": "verified_resolved"}).status)
        changed = dispatch(self.platform, self.alpha, "PATCH", "/api/actions/review-mfa", {"status": "done"})
        self.assertEqual(200, changed.status)
        self.assertEqual("user_reported_resolved", self.platform.secure.view(self.platform.current(self.alpha))["issues"][0]["status"])

    def test_action_order_places_prerequisite_before_dependent(self):
        reviewed = self.assess("1", mfa="no", shared_accounts="no", cloud_sharing="no", access="no")
        order = reviewed.data["secure"]["action_order"]
        self.assertLess(order.index("review-shared_accounts"), order.index("review-mfa"))
        self.assertLess(order.index("review-access"), order.index("review-cloud_sharing"))

    def upload(self, actor, token="a", **fields):
        data = {"request_id": token * 32, "category": "mfa", "image": b64encode(image_bytes()).decode(), "redacted": True}
        return dispatch(self.platform, actor, "POST", "/api/secure/evidence", data | fields)

    def test_capture_intake_strips_metadata_keeps_scope_and_supports_deletion(self):
        self.assess("1", mfa="no")
        added = self.upload(self.alpha, finding_id="adv-mfa")
        self.assertEqual(200, added.status)
        capture = added.data["secure"]["captures"][0]
        self.assertEqual("user_submitted_screenshot", capture["source"])
        self.assertEqual("reassessment_required", added.data["secure"]["issues"][0]["status"])
        self.assertNotIn("digest", capture)
        path = f"/api/secure/evidence/{capture['id']}"
        image = dispatch(self.platform, self.alpha, "GET", path).data
        with Image.open(BytesIO(image)) as decoded:
            self.assertEqual({}, decoded.info)
            self.assertEqual("RGB", decoded.mode)
        self.assertEqual(404, dispatch(self.platform, self.beta, "GET", path).status)
        self.assertEqual(404, dispatch(self.platform, self.beta, "DELETE", path).status)
        self.assertEqual(404, self.upload(self.beta, finding_id="adv-mfa").status)
        deleted = dispatch(self.platform, self.alpha, "DELETE", path)
        self.assertEqual("deleted", deleted.data["secure"]["captures"][0]["status"])
        self.assertEqual(404, dispatch(self.platform, self.alpha, "GET", path).status)
        self.assertEqual("deleted", self.upload(self.alpha, finding_id="adv-mfa").data["secure"]["captures"][0]["status"])

    def test_capture_retention_and_revocation(self):
        added = self.upload(self.alpha)
        capture = added.data["secure"]["captures"][0]
        path = f"/api/secure/evidence/{capture['id']}"
        with patch("cyberbridge.platform.secure_service.time", return_value=time() + 8 * 86400):
            self.assertEqual(404, dispatch(self.platform, self.alpha, "GET", path).status)
            protected = dispatch(self.platform, self.alpha, "GET", "/api/secure")
            self.assertEqual("expired", protected.data["secure"]["captures"][0]["status"])
        self.store.revoke(self.alpha)
        self.assertEqual(403, dispatch(self.platform, self.alpha, "GET", path).status)

    def test_capture_validation_and_production_gate(self):
        self.assertEqual(400, self.upload(self.alpha, redacted=False).status)
        self.assertEqual(400, self.upload(self.alpha, image=b64encode(b"not an image").decode()).status)
        with Image.new("RGB", (2049, 2048)) as pixels, BytesIO() as out:
            pixels.save(out, format="PNG")
            self.assertEqual(400, self.upload(self.alpha, image=b64encode(out.getvalue()).decode()).status)
        production = Platform(self.store)
        self.assertEqual(404, dispatch(production, self.alpha, "POST", "/api/secure/evidence", {}).status)
        self.assertFalse(dispatch(production, self.alpha, "GET", "/api/secure").data["secure"]["capture_available"])
        with self.assertRaises(HTTPError) as limited:
            parse_body(b" " * (captures.MAX_CAPTURE_BODY + 1), "application/json", captures.MAX_CAPTURE_BODY)
        self.assertEqual(413, limited.exception.status)

    def test_website_authorization_and_unsafe_user_target_are_rejected_before_transport(self):
        class MustNotConnect:
            def check(self, mode):
                raise AssertionError("Unapproved request reached transport")

        platform = Platform(self.store, website_lab=MustNotConnect())
        data = {"request_id": "a" * 32, "profile": "before", "authorized": True}
        for changed in (data | {"authorized": False}, data | {"profile": "https://example.invalid"},
                        data | {"url": "https://example.invalid"}):
            self.assertEqual(400, dispatch(platform, self.alpha, "POST", "/api/secure/website", changed).status)
        self.assertEqual(401, dispatch(platform, None, "POST", "/api/secure/website", data).status)
        self.assertEqual(404, dispatch(Platform(self.store), self.alpha, "POST", "/api/secure/website", data).status)

    def test_fixture_observations_restore_without_creating_business_findings(self):
        with WebsiteLab() as demo:
            platform = Platform(self.store, website_lab=demo)
            data = {"request_id": "b" * 32, "profile": "after", "authorized": True}
            checked = dispatch(platform, self.alpha, "POST", "/api/secure/website", data)
            self.assertEqual(200, checked.status)
            self.assertEqual(checked, dispatch(platform, self.alpha, "POST", "/api/secure/website", data))
        self.assertEqual([], checked.data["workspace"]["findings"])
        self.assertEqual([], checked.data["workspace"]["actions"])
        report = self.platform.secure.view(self.platform.current(self.alpha))["website_checks"][0]
        self.assertEqual("controlled_demo_observation", report["source"])
        self.assertEqual([], self.platform.secure.view(self.platform.current(self.beta))["website_checks"])


class FixtureTests(unittest.TestCase):
    def test_unsafe_and_rebinding_prone_targets_cannot_select_a_fixture(self):
        for invalid in ("http://localhost", "http://127.0.0.1", "http://[::1]", "192.168.0.1", "after?url=unsafe"):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                fixture_path(invalid)
        self.assertTrue(expected_redirect("https://127.0.0.1:12345/after", 12345, "after"))
        for other in ("https://localhost:12345/after", "https://127.0.0.1:12346/after", "https://example.invalid/after",
                      "https://127.0.0.1:12345/before", "https://127.0.0.1:12345/after?extra=1"):
            self.assertFalse(expected_redirect(other, 12345, "after"))

    def test_unavailable_tls_headers_and_cookies_are_unknown(self):
        rows = summarize("before", 1, None, None, tls_error=True)
        self.assertEqual("attention", rows[1]["state"])
        self.assertTrue(all(row["state"] == "unknown" for row in rows[2:]))
        report = summarize("after", 1, (308, {"location": ["https://example.invalid/"]}, {}), (200, {}, {}))
        self.assertEqual("attention", next(row["state"] for row in report if row["check"] == "HTTP to HTTPS"))
        self.assertEqual("not_applicable", next(row["state"] for row in report if row["check"] == "Cookie attributes"))

    def test_real_loopback_http_and_tls_before_after(self):
        with WebsiteLab() as fixture:
            before = {row["check"]: row for row in fixture.check("before")}
            after = {row["check"]: row for row in fixture.check("after")}
        for key in ("HTTPS response", "TLS certificate validation", "TLS certificate expiry"):
            self.assertEqual("observed", before[key]["state"])
            self.assertEqual("observed", after[key]["state"])
        for key in ("HTTP to HTTPS", "HSTS", "Content Security Policy", "Cookie attributes", "Visible version information"):
            self.assertEqual("attention", before[key]["state"])
            self.assertEqual("observed", after[key]["state"])
        self.assertNotIn("fixture=example", repr(before))

    def test_synthetic_bedrock_adapter_is_never_a_verified_finding(self):
        cleaned = captures.clean(b64encode(image_bytes()).decode())
        request = prepare(cleaned, "mfa", "image-fixture")
        self.assertIn("bytes", request["messages"][0]["content"][1]["image"]["source"])
        def envelope(data):
            return {"stopReason": "end_turn", "output": {"message": {"role": "assistant", "content": [{"text": json.dumps(data)}]}}}
        observation = {"summary": "Setting appears enabled", "region": "status", "uncertainty": "ambiguous"}
        result = parse(envelope({"observations": [observation]}), "image-fixture")
        self.assertEqual("inferred", result["provenance"])
        self.assertEqual("image-fixture", result["evidence_id"])
        with self.assertRaises(ValueError):
            parse(envelope({"observations": [observation | {"provenance": "independently_verified"}]}), "image-fixture")
        self.assertEqual("synthetic_fixture", synthetic_fixture()["status"])
