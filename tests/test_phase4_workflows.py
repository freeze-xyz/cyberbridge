import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
import unittest
from unittest.mock import patch

from cyberbridge.ai.providers import Advice
from cyberbridge.ai.specialists import SECTIONS, prepare, validate_candidate
from cyberbridge.core.context import BusinessActivity, BusinessSecurityContextEngine, ContextUnavailable
from cyberbridge.platform.activity import WorkspaceActivity
from cyberbridge.platform.http import dispatch
from cyberbridge.platform.service import Platform
from cyberbridge.platform.sqlite_store import SQLiteStore
from cyberbridge.services import recover_playbooks as playbooks
from cyberbridge.services import verify_analysis as verify
from test_platform import business


def message():
    return {"sender": "updates@relay.example", "identity": "supplier.example", "subject": "Synthetic urgent review",
            "message": "Training exercise summary: this sample refers to passwords and updated payment instructions. No real action is requested.",
            "trusted_domain": "supplier.example", "reference": "Fictional supplier contact exercise"}


def invoice():
    before = {"supplier": "Example Paperworks", "reference": "DEMO-22", "amount": "100.00", "bank": "Fictional Bank A",
              "account": "9000001234", "instructions": "Reference noted in original synthetic file"}
    after = before | {"amount": "155.20", "bank": "Fictional Bank B", "account": "8000006789", "instructions": "Synthetic changed instruction"}
    return {"previous": before, "incoming": after, "reference_confirmed": True}


def case(token="a", **fields):
    return {"request_id": token * 32, "category": "guided", "description": "Fictional exposure exercise",
            "asset_ids": [], "finding_ids": [], "exposures": ["credentials"], "symptoms": ["login"],
            "resources": ["admin"], "occurred": "2026-12-06T11:30"} | fields


class OfflineAnalysisTests(unittest.TestCase):
    def test_message_indicators_and_privacy(self):
        data = message()
        result = verify.message_report(data)
        codes = {item["code"] for item in result["indicators"]}
        self.assertTrue({"sender_mismatch", "identity_mismatch", "urgency", "secrets", "payment"}.issubset(codes))
        saved = json.dumps(result)
        self.assertNotIn(data["sender"], saved)
        self.assertNotIn(data["subject"], saved)
        self.assertNotIn(data["message"], saved)
        self.assertTrue(result["limitations"])

    def test_missing_and_matching_evidence_are_not_proof(self):
        result = verify.message_report({"sender": "", "identity": "", "subject": "", "message": ""})
        self.assertEqual({"sender_unknown", "message_missing"}, {item["code"] for item in result["indicators"]})
        same = invoice()
        same["incoming"] = same["previous"].copy()
        reported = verify.invoice_report(same, [])
        self.assertTrue(all(row["state"] == "matches" for row in reported["comparison"]))
        self.assertIsNone(reported["amount_at_review_sen"])
        self.assertIn("not proof", " ".join(reported["limitations"]))

    def test_invoice_actual_amount_masking_and_duplicates(self):
        data = invoice()
        initial = verify.invoice_report(data, [])
        self.assertEqual(15520, initial["amount_at_review_sen"])
        self.assertNotIn(data["incoming"]["account"], json.dumps(initial))
        self.assertNotIn(data["incoming"]["instructions"], json.dumps(initial))
        self.assertEqual("•••• 6789", next(row["incoming"] for row in initial["comparison"] if row["field"] == "account"))
        self.assertIn("possible_duplicate", {row["code"] for row in verify.invoice_report(data, [initial])["indicators"]})
        data["incoming"]["amount"] = ""
        self.assertIsNone(verify.invoice_report(data, [])["amount_at_review_sen"])
        with self.assertRaises(ValueError):
            verify.invoice_report(data | {"incoming": data["incoming"] | {"amount": "NaN"}}, [])

    def test_no_network_and_safe_lexical_indicators(self):
        with patch("socket.create_connection", side_effect=AssertionError("No connections allowed")), patch(
            "socket.getaddrinfo", side_effect=AssertionError("No DNS allowed"),
        ):
            result = verify.url_report({"url": "https://sample@outside.example:8080/private?token=fictional",
                                        "trusted_domain": "supplier.example"})
            self.assertEqual({"embedded_credentials", "unexpected_host", "unusual_port"}, {item["code"] for item in result["indicators"]})
            self.assertNotIn("token=fictional", json.dumps(result))
            misleading = verify.url_report({"url": "https://supplier.example.other.example", "trusted_domain": "supplier.example"})
            self.assertIn("misleading_label", {item["code"] for item in misleading["indicators"]})
            international = verify.url_report({"url": "https://müller.example"})
            self.assertIn("international_name", {item["code"] for item in international["indicators"]})
            self.assertEqual("unsupported", verify.inspect_url("file:///C:/fictional")["state"])
            self.assertEqual("unsupported", verify.inspect_url("mailto:fictional@example.invalid")["state"])

    def test_all_six_playbooks_and_escalation_order(self):
        for kind in playbooks.PLAYBOOKS:
            result = playbooks.plan(kind, ["unknown"], [], [])
            self.assertEqual(["Contain", "Preserve evidence", "Recover"], [row["phase"] for row in result["steps"]])
            self.assertTrue(result["secure_topics"])
        fraud = playbooks.plan("payment", ["money"], [], [])
        self.assertEqual("urgent", fraud["urgency"])
        self.assertIn("997", fraud["steps"][0]["text"])
        self.assertIn(playbooks.NSRC, [item["url"] for item in fraud["reporting"]])
        self.assertIn(playbooks.JPDP, [item["url"] for item in playbooks.plan("data", ["data"], [], [])["reporting"]])


class IntegratedTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "phase4.sqlite3"
        self.store = SQLiteStore(self.path)
        self.platform = Platform(self.store)
        self.alpha = "dev-meranti"
        self.beta = "dev-selat"
        self.platform.onboard(self.alpha, business("Fictional Meranti") | {"cloud": "Google Drive"})
        self.platform.onboard(self.beta, business("Fictional Selat"))

    def api(self, method, path, data=None, *, actor=None):
        return dispatch(self.platform, actor or self.alpha, method, path, data)

    def investigate(self, token="a", kind="message", data=None):
        result = self.api("POST", "/api/verify/investigations", {"request_id": token * 32, "kind": kind,
                          "asset_ids": ["onboard-email"], "inputs": data or message()})
        self.assertEqual(200, result.status, result.data)
        return result.data

    def assess(self, token, answer, **extra):
        questions = self.api("GET", "/api/secure").data["secure"]["questionnaire"]["questions"]
        answers = {item["key"]: answer if item["key"] == "mfa" else "yes" for item in questions}
        return self.api("POST", "/api/secure/assessments", {"request_id": token * 32, "answers": answers, **extra})

    def test_secure_verify_recover_reassess_in_one_workspace(self):
        baseline = self.assess("1", "no")
        self.assertEqual(200, baseline.status)
        reviewed = self.investigate()
        self.assertEqual([], reviewed["response"]["incidents"])
        investigation = reviewed["response"]["investigations"][0]
        path = f"/api/verify/investigations/{investigation['id']}/escalate"
        self.assertEqual(400, self.api("POST", path, case(confirmed_exposure=False)).status)
        opened = self.api("POST", path, case(confirmed_exposure=True)).data
        incident = opened["response"]["incidents"][0]
        self.assertEqual("account", incident["category"])
        self.assertEqual("high", incident["plan"]["urgency"])
        self.assertEqual({"observed", "self_reported"}, {item["provenance"] for item in incident["related_findings"]})
        self.assertEqual(3, len(incident["tasks"]))
        self.assertEqual(opened, self.api("POST", path, case("b", confirmed_exposure=True)).data)
        invalid = self.api("PATCH", f"/api/recover/incidents/{incident['id']}", {"status": "closed"})
        self.assertEqual(409, invalid.status)
        for step in incident["tasks"]:
            self.assertEqual(200, self.api("PATCH", f"/api/actions/{step['id']}", {"status": "done"}).status)
        self.assertEqual(200, self.api("PATCH", f"/api/recover/incidents/{incident['id']}", {"status": "closed"}).status)
        self.assertEqual(409, self.api("PATCH", f"/api/actions/{incident['tasks'][0]['id']}", {"status": "open"}).status)
        reassessed = self.assess("2", "yes", incident_id=incident["id"])
        self.assertEqual(200, reassessed.status)
        restored = Platform(SQLiteStore(self.path))
        data = dispatch(restored, self.alpha, "GET", "/api/recover").data
        latest = data["response"]["incidents"][0]
        self.assertEqual("closed", latest["status"])
        self.assertEqual(1, len(latest["assessment_ids"]))
        self.assertTrue(all(item["status"] == "done" for item in latest["tasks"]))
        self.assertEqual([], data["workspace"]["improvements"]["verified"])

    def test_duplicate_retries_and_semantic_findings(self):
        first = self.investigate()
        self.assertEqual(first, self.investigate())
        repeated = self.investigate("b")
        self.assertEqual(2, len(repeated["response"]["investigations"]))
        self.assertEqual(1, len(repeated["workspace"]["findings"]))
        self.assertEqual(2, len(repeated["workspace"]["findings"][0]["evidence_ids"]))
        self.assertEqual([], repeated["workspace"]["actions"])

    def test_cross_business_references_never_resolve(self):
        report = self.investigate()["response"]["investigations"][0]
        created = self.api("POST", f"/api/verify/investigations/{report['id']}/escalate", case(confirmed_exposure=True)).data
        incident = created["response"]["incidents"][0]
        self.assertEqual([], self.api("GET", "/api/verify", actor=self.beta).data["response"]["investigations"])
        self.assertEqual(404, self.api("DELETE", f"/api/verify/investigations/{report['id']}", actor=self.beta).status)
        self.assertEqual(404, self.api("POST", f"/api/verify/investigations/{report['id']}/escalate",
                                       case("c", confirmed_exposure=True), actor=self.beta).status)
        self.assertEqual(404, self.api("PATCH", f"/api/recover/incidents/{incident['id']}", {"status": "contained"}, actor=self.beta).status)
        self.assertEqual(404, self.api("POST", "/api/recover/incidents", case("c", finding_ids=[report["finding_id"]]), actor=self.beta).status)
        self.assertEqual(404, self.api("PATCH", f"/api/actions/{incident['tasks'][0]['id']}", {"status": "done"}, actor=self.beta).status)

    def test_expiry_removes_comparison_and_preserves_minimal_reference(self):
        created = self.investigate(kind="invoice", data=invoice())
        item = created["response"]["investigations"][0]
        self.assertNotIn("invoice_key", item["report"])
        with patch("cyberbridge.platform.response_service.time", return_value=time() + 31 * 86400):
            result = self.api("GET", "/api/verify").data
            self.assertEqual([], result["response"]["investigations"])
        retained = self.platform.current(self.alpha).investigations[item["id"]]
        self.assertEqual("expired", retained["state"])
        self.assertNotIn("report", retained)
        self.assertEqual(item["finding_id"], retained["finding_id"])

    def test_context_is_scoped_and_preserves_related_records(self):
        self.assess("1", "no")
        self.investigate()
        self.api("POST", "/api/recover/incidents", case("d", asset_ids=["onboard-email"]))
        scope = self.platform.scope(self.alpha)
        workspace = self.platform.current(self.alpha)
        engine = BusinessSecurityContextEngine(self.platform.access, workspace.business_repository(scope), WorkspaceActivity(workspace))
        context = engine.load(self.alpha, scope.business_id, ("onboard-email",))
        self.assertEqual(1, len(context.activity.assessments))
        self.assertEqual(1, len(context.activity.investigations))
        self.assertEqual(1, len(context.activity.incidents))
        self.assertTrue(context.activity.outstanding_actions)
        self.assertTrue(context.activity.reassessments)

        class BadSource:
            def activity(self, given_scope, asset_ids):
                return BusinessActivity("wrong-business")

        engine = BusinessSecurityContextEngine(self.platform.access, workspace.business_repository(scope), BadSource())
        with self.assertRaises(ContextUnavailable):
            engine.load(self.alpha, scope.business_id)

    def test_no_false_verification_or_reassessment_of_unknown_case(self):
        case_data = self.api("POST", "/api/recover/incidents", case("c")).data["response"]["incidents"][0]
        self.assertEqual(400, self.api("PATCH", f"/api/recover/incidents/{case_data['id']}", {"status": "verified"}).status)
        self.assertEqual(404, self.assess("1", "yes", incident_id="incident-" + "f" * 32).status)


class SpecialistTests(unittest.TestCase):
    def test_schemas_and_evidence_references_are_allowlisted(self):
        for name in ("secure", "verify", "recover"):
            prepared = prepare(name, {"ev-example": "self_reported_gap"})
            self.assertTrue(prepared.request.system)
            self.assertEqual(set(SECTIONS), set(prepared.response_schema["properties"]))
        with self.assertRaises(ValueError):
            prepare("verify", {"ev-example": "untrusted message content"})
        prepared = prepare("verify", {"ev-example": "observed_review_indicator"})
        payload = {key: [] for key in SECTIONS}
        payload["evidence_interpretation"] = [{"statement": "Independently confirm this request.", "evidence_ids": ["ev-example"], "uncertainty": "limited"}]
        synthetic = validate_candidate(prepared, Advice(json.dumps(payload), "synthetic", True))
        self.assertEqual(("synthetic_fixture", "inferred"), (synthetic["status"], synthetic["provenance"]))
        payload["evidence_interpretation"][0]["evidence_ids"] = ["ev-unavailable"]
        with self.assertRaises(ValueError):
            validate_candidate(prepared, Advice(json.dumps(payload), "synthetic", True))
