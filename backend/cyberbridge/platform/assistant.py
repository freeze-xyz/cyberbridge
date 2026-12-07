"""Read-only guidance from scoped records and a separate synthetic Bedrock pilot."""

from time import time

from ..ai import guidance, image_fixture
from ..ai.pilot import Pilot, PilotSettings, provider
from ..ai.providers import AIProviderError
from ..config import ConfigurationError
from ..core.context import BusinessSecurityContextEngine
from ..core.models import AssetKind
from ..core.validation import identifier
from . import inputs
from .activity import WorkspaceActivity
from .recovery_context import describe_finding
from .service import MissingRecord

ROUTE_COPY = {
    "secure": ("Review the setting with the person who manages it. Use Secure to record a reassessment.",
               "Semak tetapan bersama orang yang menguruskannya. Gunakan Secure untuk merekodkan penilaian semula."),
    "verify": ("Slow down and verify the request through a trusted channel. A review can explain warning signs.",
               "Berhenti seketika dan semak permintaan melalui saluran dipercayai. Semakan boleh menjelaskan tanda amaran."),
    "recover": ("If your team reports exposure, open Recover and use the checklist for the affected service.",
                "Jika pasukan melaporkan pendedahan, buka Recover dan gunakan senarai semak untuk perkhidmatan terjejas."),
}
LIMITED = ("Use these records as context. Check with the person who manages the affected service.",
           "Gunakan rekod ini sebagai konteks. Semak dengan orang yang mengurus perkhidmatan terjejas.")
INSUFFICIENT = ("There is not enough evidence here to decide what happened or confirm a control is working.",
                "Bukti di sini tidak mencukupi untuk menentukan apa yang berlaku atau mengesahkan kawalan berfungsi.")


def _fact(record_id: str, summary: str, provenance: str, target: str, evidence_ids=()) -> dict:
    return {"id": record_id, "text": summary, "provenance": provenance, "link": target, "evidence_ids": list(evidence_ids)}


class WorkspaceAssistant:
    def __init__(self, platform, pilot: Pilot | None = None) -> None:
        self.platform = platform
        self.pilot = pilot

    def _workspace(self, actor):
        scope = self.platform.scope(actor)
        if scope is None:
            raise MissingRecord("Finish business onboarding first")
        return scope, self.platform.store.load(scope).workspace

    def status(self) -> dict:
        try:
            approved = self.pilot is not None or PilotSettings.approved() is not None
        except ConfigurationError:
            return {"live_synthetic": False, "configuration_issue": True}
        return {"live_synthetic": approved, "configuration_issue": False}

    def _live(self, data) -> Pilot:
        if data["approved"] is not True:
            raise ValueError("Approve this synthetic request and its global routing before sending it")
        if self.pilot is not None:
            return self.pilot
        try:
            settings = PilotSettings.approved()
        except ConfigurationError:
            settings = None
        if settings is None:
            raise AIProviderError("The Bedrock pilot is disabled or lacks routing approval.", "pilot_disabled")
        return Pilot(settings, self.platform.store, lambda: provider(settings))

    def ask(self, actor: str, data: object) -> dict:
        scope, workspace = self._workspace(actor)
        data = inputs.fields(data, {"mode", "locale"}, {
            "question", "focus", "previous", "asset_id", "case_id", "route", "approved", "request_id",
        })
        locale = inputs.choice(data["locale"], guidance.LOCALES, "language")
        if data["mode"] == "live_synthetic":
            inputs.fields(data, {"mode", "locale", "route", "approved", "request_id"})
            route = inputs.choice(data["route"], guidance.ROUTES, "specialist")
            request_id = inputs.operation_id(data["request_id"])
            pilot = self._live(data)
            (codes, certainty), usage = pilot.invoke(scope, request_id, route)
            label = guidance.translate(guidance.SYNTHETIC_LABELS[route], locale)
            provenance = guidance.SYNTHETIC[route][1]
            return self._reply(route, locale, "live_synthetic", [],
                               [_fact(f"fixture-{route}", label, provenance, "")], codes, certainty, usage)

        inputs.fields(data, {"mode", "locale", "question"}, {"focus", "previous", "asset_id", "case_id"})
        inputs.choice(data["mode"], ("offline",), "mode")
        raw = data["question"]
        if type(raw) is not str or len(raw) > 1_200 or any(not char.isprintable() and char not in "\n\r\t" for char in raw):
            raise ValueError("Enter a question of up to 1200 characters")
        question = " ".join(raw.split())
        if not question:
            raise ValueError("Enter a question")
        focus = inputs.choice(data.get("focus", "auto"), ("auto", *guidance.ROUTES), "specialist")
        previous = inputs.choice(data.get("previous", "auto"), ("auto", *guidance.ROUTES), "previous specialist")
        route = guidance.route_question(question, focus, previous)
        selected = ()
        case_id = data.get("case_id")
        if "case_id" in data:
            identifier(case_id, "case ID")
            if case_id.startswith("verify-"):
                case_record = workspace.investigations.get(case_id)
                if not case_record or case_record["state"] != "active" or case_record["expires_at"] <= time():
                    raise MissingRecord("Investigation is unavailable")
                route = "verify"
            else:
                case_record = workspace.recoveries.get(case_id)
                if not case_record:
                    raise MissingRecord("Incident is unavailable")
                route = "recover"
            selected = tuple(case_record["asset_ids"])
            if "asset_id" in data:
                raise ValueError("The selected case supplies its own assets")
        if "asset_id" in data:
            identifier(data["asset_id"], "asset ID")
            selected = (data["asset_id"],)
        elif case_id is None:
            selected = tuple(asset.record_id for asset in workspace.assets
                             if len(asset.label) >= 4 and asset.label.casefold() in question.casefold())[:3]
        engine = BusinessSecurityContextEngine(self.platform.access, workspace.business_repository(scope), WorkspaceActivity(workspace))
        context = engine.load(actor, scope.business_id, selected)
        if route is None:
            message = guidance.translate(("I can help with security settings, suspicious messages and incident response. Choose a service or ask about one of those topics.",
                                          "Saya boleh membantu dengan tetapan keselamatan, mesej mencurigakan dan tindak balas insiden. Pilih perkhidmatan atau tanya tentang topik tersebut."), locale)
            return {"mode": "offline", "route": None, "link": "", "messages": [message], "facts": [], "steps": [],
                    "step_provenance": "guidance", "basis_ids": [], "uncertainty": "", "usage": None}
        facts, codes = self._ground(route, question.casefold(), workspace, context, locale, case_id)
        has_relevant_evidence = any(fact["link"] not in ("assets", "settings") for fact in facts)
        return self._reply(route, locale, "offline", [guidance.translate(ROUTE_COPY[route], locale)],
                           facts, codes, "limited" if has_relevant_evidence else "insufficient", None)

    @staticmethod
    def _reply(route, locale, mode, messages, facts, codes, certainty, usage):
        return {"mode": mode, "route": route, "link": guidance.LINKS[route], "messages": messages, "facts": facts,
                "steps": guidance.suggestions(route, codes, locale), "step_provenance": "inferred" if usage else "guidance",
                "basis_ids": [fact["id"] for fact in facts] if usage else [],
                "uncertainty": guidance.translate(LIMITED if certainty == "limited" else INSUFFICIENT, locale), "usage": usage}

    @staticmethod
    def _ground(route, question, workspace, context, locale, case_id):
        activity = context.activity
        assets = context.assets
        t = lambda en, ms: guidance.translate((en, ms), locale)
        facts = []
        incident = None
        if assets:
            facts.append(_fact(assets[0].record_id, f'{t("Registered asset", "Aset berdaftar")} · {assets[0].label}',
                               "self_reported", "assets"))
        elif not case_id:
            facts.append(_fact(context.profile.business_id,
                               f'{t("Business profile", "Profil perniagaan")} · {context.profile.display_name}',
                               "self_reported", "settings"))
        live_investigations = [workspace.investigations[item["id"]] for item in activity.investigations
                               if workspace.investigations[item["id"]]["state"] == "active"
                               and workspace.investigations[item["id"]]["expires_at"] > time()]
        investigation_ids = {item["finding_id"] for item in live_investigations}
        evidence = {record.record_id for record in workspace.evidence}
        findings = {item.record_id: item for item in activity.findings
                    if set(item.evidence_ids) <= evidence and (item.module_id != "verify" or item.record_id in investigation_ids)}
        topic_id = None

        if route == "secure":
            words = ("backup", "sandaran", "restore")
            if any(word in question for word in words):
                topic = "restore_test"
                topic_id = "adv-backups"
            elif "website" in question or any(asset.kind is AssetKind.WEBSITE for asset in assets):
                topic = "website"
                topic_id = "adv-website"
            elif any(word in question for word in ("sharing", "folder", "kongsi")):
                topic = "sharing"
                topic_id = "adv-cloud_sharing"
            else:
                topic = {"Google Workspace": "google", "Microsoft 365": "microsoft"}.get(workspace.onboarding.get("email"), "mfa")
                topic_id = "adv-mfa"
            codes = (topic, "reassess", "inventory")
        elif route == "verify":
            recent = workspace.investigations[case_id] if case_id else max(
                live_investigations, key=lambda item: item["recorded_at"], default=None)
            invoice = "invoice" in question or "invois" in question or bool(recent and recent["kind"] == "invoice")
            codes = ("pause", "trusted_contact", "invoice" if invoice else "exposure")
            if recent and recent["evidence_id"] in evidence:
                target = f'verify-case-{recent["id"]}'
                signals = recent["report"]["indicators"]
                changes = [row for row in recent["report"]["comparison"] if row["state"] == "changed"] if recent["kind"] == "invoice" else []
                if changes:
                    count = len(changes)
                    observation = t(f"{count} submitted invoice fields differ.", f"{count} medan invois yang dihantar berbeza.")
                elif signals:
                    observation = signals[0]["title"]
                else:
                    observation = t("The review recorded no supported warning signs.",
                                    "Semakan tidak merekodkan tanda amaran yang dikenal pasti.")
                facts.append(_fact(recent["id"], observation, "observed", target, (recent["evidence_id"],)))
        else:
            incident = next((item for item in workspace.incidents if item.record_id == case_id), None) if case_id else (
                activity.incidents[-1] if activity.incidents else None)
            detail = workspace.recoveries.get(incident.record_id, {}) if incident else {}
            exposure = "credentials" if "credentials" in detail.get("exposures", ()) else "contact_admin"
            if "money" in detail.get("exposures", ()):
                exposure = "payment"
            codes = (exposure, "preserve", "checklist", "follow_up")
            if incident:
                target = f"recover-case-{incident.record_id}"
                facts.append(_fact(incident.record_id, f'{t("Reported incident", "Insiden dilaporkan")} · {incident.title}',
                                   "self_reported", target))
                related = [findings[key] for key in incident.finding_ids if key in findings]
                for item in related[:2]:
                    detail = describe_finding(workspace, item, int(time()))
                    summary = item.summary
                    if detail["state"] == "reported_resolved":
                        summary += " " + t("The business later reported it resolved.", "Perniagaan kemudian melaporkan isu ini telah diselesaikan.")
                    elif item.module_id == "secure" and detail["state"] in ("historical", "needs_reassessment"):
                        summary += " " + t("Confirm the current setting.", "Sahkan tetapan semasa.")
                    facts.append(_fact(item.record_id, summary, item.provenance.value, target, item.evidence_ids))

        if route in ("secure", "verify"):
            latest = findings.get(topic_id) or max((item for item in findings.values() if item.module_id == "secure"),
                                                   key=lambda item: item.recorded_at, default=None)
            if latest:
                issue = next((item for item in workspace.secure.get("issues", {}).values()
                              if item["finding_id"] == latest.record_id), {})
                summary = f'{t("Recorded Secure finding", "Penemuan Secure direkodkan")} · {latest.summary}'
                if issue.get("status") == "user_reported_resolved":
                    summary += f' {t("The business now reports it resolved.", "Perniagaan kini melaporkan isu ini telah diselesaikan.")}'
                elif issue.get("status") == "reassessment_required":
                    summary += f' {t("Reassessment is required.", "Penilaian semula diperlukan.")}'
                facts.append(_fact(latest.record_id, summary, latest.provenance.value, "secure-findings", latest.evidence_ids))
        action = next((item for item in reversed(activity.outstanding_actions)
                       if not (route == "recover" and incident and item.incident_id != incident.record_id)), None)
        if action:
            facts.append(_fact(action.record_id, f'{t("Outstanding action", "Tindakan tertunggak")} · {action.title}',
                               "self_reported", "actions"))
        return facts[:5], codes

    def screenshot(self, actor: str, data: object) -> dict:
        scope, workspace = self._workspace(actor)
        data = inputs.fields(data, {"mode", "locale"}, {"category", "capture_id", "request_id", "approved"})
        locale = inputs.choice(data["locale"], guidance.LOCALES, "language")
        mode = inputs.choice(data["mode"], ("offline", "synthetic_fixture", "live_synthetic"), "mode")
        usage = None
        if mode == "offline":
            inputs.fields(data, {"mode", "locale", "capture_id"})
            identifier(data["capture_id"], "evidence ID")
            record = workspace.secure.get("captures", {}).get(data["capture_id"])
            if not record or record["status"] != "retained" or record["expires"] <= time():
                raise MissingRecord("Screenshot evidence is unavailable")
            candidate = {"evidence_id": record["id"], "setting": record["label"], "value": "UNKNOWN", "uncertainty": "insufficient"}
            target = "secure-evidence"
            provenance = "unknown"
        else:
            category = inputs.choice(data.get("category"), tuple(image_fixture.FIXTURES), "screenshot category")
            target = ""
            if mode == "live_synthetic":
                inputs.fields(data, {"mode", "locale", "category", "approved", "request_id"})
                request_id = inputs.operation_id(data["request_id"])
                pilot = self._live(data)
                candidate, usage = pilot.invoke(scope, request_id, "image", category=category)
                provenance = "inferred" if candidate["value"] != "UNKNOWN" else "unknown"
            else:
                inputs.fields(data, {"mode", "locale", "category"})
                setting, value = image_fixture.FIXTURES[category]
                candidate = {"evidence_id": f"fixture-{category}", "setting": setting, "value": value, "uncertainty": "limited"}
                provenance = "synthetic_fixture"
        explanation = INSUFFICIENT if candidate["value"] == "UNKNOWN" else (
            "This result describes a label in a training screenshot. Check configuration in the actual platform.",
            "Keputusan ini menerangkan label dalam tangkapan skrin latihan. Semak tetapan dalam platform sebenar.",
        )
        return candidate | {"mode": mode, "provenance": provenance, "link": target, "usage": usage,
                            "explanation": guidance.translate(explanation, locale)}
