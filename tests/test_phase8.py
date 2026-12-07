"""Recover persistence, queue guidance and fixed Verify evaluation cases."""

from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from cyberbridge.core.models import Action, ActionStatus
from cyberbridge.platform.http import dispatch
from cyberbridge.platform.response_service import fingerprint
from cyberbridge.platform.service import Platform
from cyberbridge.platform.sqlite_store import SQLiteStore
from cyberbridge.services import recover_playbooks, verify_analysis
from test_phase4_workflows import case, invoice, message
from test_platform import business


def submit(platform, actor, method, path, data=None):
    return dispatch(platform, actor, method, path, data)


def sample(row):
    return {"sender": f'fictional@{row.get("sender_domain", "supplier.example")}', "identity": "",
            "subject": row["subject"], "message": row["body"], "trusted_domain": "supplier.example"}


class Phase8Tests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "scenario.sqlite3"
        self.store = SQLiteStore(self.file)
        self.platform = Platform(self.store)
        self.first, self.other = "dev-demo-one", "dev-demo-two"
        self.platform.onboard(self.first, business("Fictional Melati") | {"cloud": "Google Drive"})
        self.platform.onboard(self.other, business("Fictional Sena") | {"email": "Microsoft 365", "sector": "Healthcare and wellness"})

    def request(self, method, path, data=None, *, actor=None, status=200):
        result = submit(self.platform, actor or self.first, method, path, data)
        self.assertEqual(status, result.status, result.data)
        return result.data

    def assess(self, mfa, *, actor=None, incident=None):
        questions = self.request("GET", "/api/secure", actor=actor)["secure"]["questionnaire"]["questions"]
        payload = {"request_id": uuid4().hex, "answers": {q["key"]: mfa if q["key"] == "mfa" else "yes" for q in questions}}
        if incident:
            payload["incident_id"] = incident
        return self.request("POST", "/api/secure/assessments", payload, actor=actor)

    def review(self, kind, payload, actor=None):
        request = {"request_id": uuid4().hex, "kind": kind, "asset_ids": ["onboard-email"], "inputs": payload}
        return self.request("POST", "/api/verify/investigations", request, actor=actor)["response"]["investigations"][-1]

    def incident(self, payload, *, origin=None, actor=None):
        path = f'/api/verify/investigations/{origin["id"]}/escalate' if origin else "/api/recover/incidents"
        return self.request("POST", path, payload, actor=actor)["response"]["incidents"][-1]

    def test_all_playbooks_persist_full_steps_and_reload_for_two_profiles(self):
        for actor, resources in ((self.first, []), (self.other, ["records", "admin"])):
            for category in recover_playbooks.PLAYBOOKS:
                with self.subTest(actor=actor, category=category):
                    payload = case(request_id=uuid4().hex, category=category, occurred="", exposures=[], symptoms=[],
                                   resources=resources)
                    initial = self.incident(payload, actor=actor)
                    self.assertEqual(initial["id"], self.incident(payload, actor=actor)["id"])
                    self.assertEqual(category, initial["category"])
                    if category in ("website", "files", "ransomware"):
                        self.assertGreater(len(initial["tasks"][-1]["instructions"]), 120)
                    for task in initial["tasks"]:
                        self.assertLessEqual(len(task["title"]), 120)
                        self.request("PATCH", f'/api/actions/{task["id"]}', {"status": "done"}, actor=actor)
                    self.request("PATCH", f'/api/recover/incidents/{initial["id"]}', {"status": "closed"}, actor=actor)
        self.platform = Platform(SQLiteStore(self.file))
        for actor in (self.first, self.other):
            cases = self.request("GET", "/api/recover", actor=actor)["response"]["incidents"]
            self.assertEqual(6, len(cases))
            self.assertTrue(all(item["status"] == "closed" and len(item["tasks"]) == 3 and
                                all(task["status"] == "done" and task["instructions"] for task in item["tasks"]) for item in cases))

    def test_account_case_changes_with_current_mfa_and_preserves_completed_actions(self):
        self.assess("no")
        self.assess("no", actor=self.other)
        self.assess("yes", actor=self.other)
        origin = self.review("message", message())
        other_origin = self.review("message", message(), self.other)
        self.assertEqual(origin["report"], other_origin["report"])
        self.assertIsNotNone(origin["workspace_follow_up"])
        self.assertIsNone(other_origin["workspace_follow_up"])
        left = self.incident(case(confirmed_exposure=True), origin=origin)
        right = self.incident(case("b", confirmed_exposure=True), origin=other_origin, actor=self.other)
        self.assertEqual("elevated", left["plan"]["priority"])
        self.assertIn("enable MFA", left["tasks"][0]["instructions"])
        self.assertIn("Google Workspace", left["tasks"][0]["instructions"])
        self.assertIn("review active sessions", right["tasks"][0]["instructions"])
        self.assertNotIn("enable MFA", right["tasks"][0]["instructions"])
        self.assertIn("second sign-in step remains enabled", right["tasks"][-1]["instructions"])
        self.assertEqual("reported_resolved", right["plan"]["context"][0]["state"])
        self.assertEqual("self_reported", right["plan"]["context"][0]["provenance"])
        task = left["tasks"][0]
        self.request("PATCH", f'/api/actions/{task["id"]}', {"status": "done"})
        self.assess("yes", incident=left["id"])
        updated = self.request("GET", "/api/recover")["response"]["incidents"][0]
        self.assertEqual([task["id"] for task in left["tasks"]], [task["id"] for task in updated["tasks"]])
        self.assertEqual(task["instructions"], updated["tasks"][0]["instructions"])
        self.assertEqual("done", updated["tasks"][0]["status"])
        self.assertEqual(updated["tasks"][1]["title"], updated["plan"]["next_action"])
        self.assertEqual(1, len(updated["assessment_ids"]))
        self.assertTrue(any(item["state"] == "reported_resolved" for item in updated["related_findings"]))
        reply = self.request("POST", "/api/assistant", {"mode": "offline", "locale": "en", "question": "Explain",
                                                     "case_id": left["id"]})
        self.assertTrue(any("later reported it resolved" in f["text"] for f in reply["facts"]))
        self.assertFalse(any(f["provenance"] == "independently_verified" for f in reply["facts"]))

    def test_payment_escalation_uses_changed_fields_without_verdict_and_respects_expiry(self):
        report = self.review("invoice", invoice())
        path = f'/api/verify/investigations/{report["id"]}/escalate'
        payload = case(category="payment", exposures=["money"], symptoms=["payment"], confirmed_exposure=True)
        self.request("POST", path, payload, actor=self.other, status=404)
        self.request("POST", path, payload | {"confirmed_exposure": False}, status=400)
        stored = self.incident(payload, origin=report)
        self.assertEqual("urgent", stored["plan"]["urgency"])
        self.assertIn("997", stored["tasks"][0]["instructions"])
        self.assertIn("previously trusted contact", stored["tasks"][0]["instructions"])
        self.assertIn("second authorized person", stored["tasks"][-1]["instructions"])
        self.assertEqual("observed", stored["plan"]["context"][0]["provenance"])
        self.assertNotIn(invoice()["incoming"]["account"], json.dumps(stored))
        self.assertIn("still need confirmation", stored["plan"]["context"][0]["reason"])
        self.request("DELETE", f'/api/verify/investigations/{report["id"]}')
        retained = self.request("GET", "/api/recover")["response"]["incidents"][0]
        self.assertFalse(retained["investigation_available"])
        self.assertEqual([], retained["plan"]["context"])
        self.assertIn("997", retained["tasks"][0]["instructions"])
        self.assertEqual(stored["id"], self.incident(payload, origin=report)["id"])

    def test_conflicting_symptoms_preserve_both_urgent_safety_actions(self):
        result = self.incident(case(category="account", exposures=["credentials", "money", "data"],
                                    symptoms=["encryption", "login"]))
        self.assertEqual("ransomware", result["category"])
        self.assertEqual("account", result["selected_category"])
        self.assertIn("Several incident types may apply", result["plan"]["uncertainty"])
        immediate = " ".join(result["plan"]["immediate"])
        for phrase in ("997", "isolate affected devices", "privacy lead", "active sessions"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, immediate)
        self.assertIn("isolate affected devices", result["tasks"][0]["instructions"])
        self.assertNotIn("verify the invoice", result["tasks"][0]["instructions"])

    def test_age_scope_and_unsupported_questions_do_not_drive_remediation(self):
        self.assess("no")
        self.platform._change(self.first, lambda scope, ws: replace(ws, secure=ws.secure | {
            "issues": ws.secure["issues"] | {"mfa": ws.secure["issues"]["mfa"] | {"updated": "2020-01-01T00:00:00+00:00"}}
        }))
        old = self.incident(case(asset_ids=["onboard-email"]))
        self.assertEqual("historical", old["plan"]["context"][0]["state"])
        self.assertNotIn("enable MFA", old["tasks"][0]["instructions"])
        unrelated = self.incident(case("b", asset_ids=["onboard-website"]))
        self.assertEqual([], unrelated["plan"]["context"])
        reply = self.request("POST", "/api/assistant", {"mode": "offline", "locale": "en", "question": "A recipe for orange cake"})
        self.assertIsNone(reply["route"])
        self.assertEqual([], reply["steps"])

    def test_invalid_inputs_and_foreign_progress_remain_rejected(self):
        for key, value in (("category", "invalid"), ("symptoms", ["login", "login"]), ("exposures", ["none", "money"]),
                           ("resources", ["other"]), ("occurred", "nonsense"), ("description", "")):
            with self.subTest(key=key):
                self.request("POST", "/api/recover/incidents", case(**{key: value}), status=400)
        result = self.incident(case())
        self.request("PATCH", f'/api/actions/{result["tasks"][0]["id"]}', {"status": "done"}, actor=self.other, status=404)
        self.request("PATCH", f'/api/recover/incidents/{result["id"]}', {"status": "closed"}, status=409)
        self.request("POST", "/api/recover/incidents", case(category="files"), status=409)

    def test_old_actions_and_message_receipts_survive_upgrade(self):
        stored = self.incident(case())
        task_id = stored["tasks"][0]["id"]
        old = "Contact your trusted administrator from a clean device."
        self.platform._change(self.first, lambda scope, ws: replace(ws, actions=tuple(
            Action(scope.business_id, item.record_id, old, ActionStatus.DONE, incident_id=item.incident_id)
            if item.record_id == task_id else item for item in ws.actions)))
        reopened = self.request("GET", "/api/recover")["response"]["incidents"][0]
        self.assertEqual(old, reopened["tasks"][0]["instructions"])
        pre = self.review("message", message())
        token = pre["id"].removeprefix("verify-")
        old_report = verify_analysis.message_report(message(), legacy_receipt=True)
        self.platform._change(self.first, lambda scope, ws: replace(ws, investigations=ws.investigations | {pre["id"]: (
            {k: v for k, v in ws.investigations[pre["id"]].items() if k != "receipt_version"} | {
                "report": old_report, "receipt": fingerprint(["message", ["onboard-email"], old_report]),
            })}))
        replay = self.request("POST", "/api/verify/investigations", {"request_id": token, "kind": "message",
                              "asset_ids": ["onboard-email"], "inputs": message()})
        self.assertEqual([pre["id"]], [item["id"] for item in replay["response"]["investigations"]])

    def test_dashboard_uses_the_current_adaptive_question_set(self):
        initial = self.request("GET", "/api/workspace")["workspace"]
        topics = len(self.request("GET", "/api/secure")["secure"]["questionnaire"]["questions"])
        self.assertEqual(8, topics)
        self.assertEqual({"answered": 0, "total": topics}, initial["coverage"])
        self.assess("no")
        updated = self.request("GET", "/api/workspace")["workspace"]
        self.assertEqual(topics, updated["coverage"]["total"])
        self.assertEqual(topics, updated["coverage"]["answered"])

    def test_verify_corpus_regresses_on_synthetic_behaviors_only(self):
        cases = json.loads((Path(__file__).parents[1] / "examples/phase8-verify-evaluation.json").read_text(encoding="utf-8"))["cases"]
        false_signals = []
        missing = []
        for row in cases:
            with self.subTest(row=row["id"]):
                result = verify_analysis.message_report(sample(row))
                self.assertNotIn(row["body"], json.dumps(result, ensure_ascii=False))
                if row["label"] == "legitimate" and result["indicators"]:
                    false_signals.append(row["id"])
                if row["label"] == "suspicious" and not result["indicators"]:
                    missing.append(row["id"])
                self.assertIn("actual sender were not verified", result["limitations"][0])
        self.assertEqual([], false_signals)
        self.assertEqual(["extension-10"], missing)
