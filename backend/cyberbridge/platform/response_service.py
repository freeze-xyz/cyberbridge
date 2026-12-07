"""Coordinate scoped, deterministic Verify and Recover transactions."""

from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
import json
from time import time
from typing import TYPE_CHECKING

from ..core.context import BusinessSecurityContextEngine
from ..core.models import Action, ActionStatus, Evidence, Incident, IncidentStatus
from ..core.modules import ModuleRequest, ModuleRunner
from ..core.validation import identifier, identifiers
from ..services import recover_playbooks as playbooks
from ..services import verify_analysis as verify
from . import inputs
from .activity import WorkspaceActivity
from .recovery_context import control_state, describe_finding, recovery_plan
from .service import BusinessConflict, MissingRecord

if TYPE_CHECKING:
    from .service import Platform
    from .storage import Workspace

REPORT_TTL = 30 * 86400
ANALYZE = {"message": verify.message_report, "invoice": lambda data: verify.invoice_report(data, []), "url": verify.url_report}
CASE_CAP = 30
INVESTIGATION_LABELS = {"message": "Message review", "invoice": "Invoice comparison", "url": "URL structure review"}


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def fingerprint(payload: object) -> str:
    """Receipts hash derived data, never a raw message or a full account number."""
    return sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _references(value: object, available: set[str], name: str) -> list[str]:
    if not isinstance(value, list):
        raise ValueError(f"Select valid {name}")
    identifiers(tuple(value), name, 8)
    if not set(value).issubset(available):
        raise MissingRecord(f"One or more selected {name} are unavailable")
    return value


def _retire(record: dict, state: str) -> dict:
    return {key: record[key] for key in ("id", "kind", "asset_ids", "recorded_at", "evidence_id", "finding_id", "receipt", "expires_at")} | {
        "state": state, "receipt_version": record.get("receipt_version", 1),
    }


def _is_active(record: dict, now: int) -> bool:
    return record["state"] == "active" and record["expires_at"] > now


def _expire(workspace: "Workspace", now: int) -> "Workspace":
    old = workspace.investigations
    updated = {key: _retire(item, "expired") if item["state"] == "active" and item["expires_at"] <= now else item
               for key, item in old.items()}
    if updated == old:
        return workspace
    return replace(workspace, investigations=updated)


class ResponseWorkspace:
    def __init__(self, platform: "Platform") -> None:
        self.platform = platform

    def _runner(self, scope, workspace, evidence: Evidence | None = None) -> ModuleRunner:
        repository = workspace.business_repository(scope)
        if evidence:
            repository.add(scope, evidence)
        context = BusinessSecurityContextEngine(self.platform.access, repository, WorkspaceActivity(workspace))
        return ModuleRunner(self.platform.registry, context, repository)

    def current(self, actor: str) -> "Workspace":
        now = int(time())
        workspace = self.platform.current(actor)
        if workspace is None:
            raise MissingRecord("Finish business onboarding first")
        if _expire(workspace, now) is workspace:
            return workspace
        return self.platform._change(actor, lambda scope, current: _expire(current, now))

    def investigate(self, actor: str, data: object) -> "Workspace":
        data = inputs.fields(data, {"request_id", "kind", "asset_ids", "inputs"})
        kind = inputs.choice(data["kind"], verify.KINDS, "investigation type")
        case_id = f"verify-{inputs.operation_id(data['request_id'])}"
        # Resolve the member before processing the submitted material.
        self.current(actor)
        report = ANALYZE[kind](data["inputs"])
        now = int(time())

        def create(scope, workspace):
            workspace = _expire(workspace, now)
            selected = _references(data["asset_ids"], {item.record_id for item in workspace.assets}, "assets")
            receipt = fingerprint([kind, sorted(selected), report])
            existing = workspace.investigations.get(case_id)
            if existing:
                if kind == "message" and existing.get("receipt_version", 1) == 1:
                    receipt = fingerprint([kind, sorted(selected), verify.message_report(data["inputs"], legacy_receipt=True)])
                if existing["receipt"] != receipt:
                    raise BusinessConflict("This request ID already belongs to a different investigation")
                return workspace
            prior = [item["report"] for item in workspace.investigations.values() if _is_active(item, now) and item["kind"] == "invoice"]
            if sum(_is_active(item, now) for item in workspace.investigations.values()) >= 40:
                raise BusinessConflict("This workspace has reached its active investigation limit")
            result = verify.invoice_report(data["inputs"], prior) if kind == "invoice" else report
            evidence = Evidence(scope.business_id, f"ev-{case_id}", f"Redacted {INVESTIGATION_LABELS[kind].lower()} report", actor)
            codes = {item["code"] for item in result["indicators"]}
            matching = next((item["finding_id"] for item in workspace.investigations.values()
                             if _is_active(item, now) and item["receipt"] == receipt and item["finding_id"]
                             and {signal["code"] for signal in item["report"]["indicators"]} == codes), None)
            findings = workspace.findings
            if matching:
                findings = tuple(replace(item, evidence_ids=(*item.evidence_ids, evidence.record_id))
                                 if item.record_id == matching and len(item.evidence_ids) < 50 else item for item in findings)
            else:
                proposed = self._runner(scope, workspace, evidence).run(actor, scope.business_id, ModuleRequest(
                    "verify", asset_ids=tuple(selected), parameters={"investigation_id": case_id, "evidence_id": evidence.record_id,
                                                                     "kind": kind, "review": bool(codes)},
                )).findings
                matching = proposed[0].record_id if proposed else None
                findings = (*findings, *proposed)
            record = {"id": case_id, "kind": kind, "asset_ids": selected, "recorded_at": now_iso(),
                      "evidence_id": evidence.record_id, "finding_id": matching,
                      "receipt": receipt, "receipt_version": 2, "expires_at": now + REPORT_TTL, "state": "active", "report": result}
            return replace(workspace, investigations=workspace.investigations | {case_id: record},
                           evidence=(*workspace.evidence, evidence), findings=findings)

        return self.platform._change(actor, create)

    def remove_investigation(self, actor: str, case_id: str) -> "Workspace":
        identifier(case_id, "investigation ID")

        def remove(scope, workspace):
            record = workspace.investigations.get(case_id)
            if not record:
                raise MissingRecord("Investigation is unavailable")
            if record["state"] != "active":
                return workspace
            return replace(workspace, investigations=workspace.investigations | {case_id: _retire(record, "deleted")})

        return self.platform._change(actor, remove)

    def report_incident(self, actor: str, data: object, *, investigation_id: str | None = None) -> "Workspace":
        required = {"request_id", "category", "description", "asset_ids", "finding_ids", "exposures", "symptoms", "resources"}
        data = inputs.fields(data, required, {"occurred", "confirmed_exposure"} if investigation_id else {"occurred"})
        case_id = f"incident-{inputs.operation_id(data['request_id'])}"
        # A bounded note helps the user describe the event, but the snapshot stores only structured selections.
        description = verify.plain(data["description"], "incident description", 1600, multiline=True)
        if not description and not investigation_id:
            raise ValueError("Describe the incident briefly without sensitive details")
        if investigation_id:
            identifier(investigation_id, "investigation ID")
        occurred = verify.plain(data.get("occurred", ""), "approximate incident time", 16)
        if occurred:
            try:
                if datetime.strptime(occurred, "%Y-%m-%dT%H:%M").strftime("%Y-%m-%dT%H:%M") != occurred:
                    raise ValueError
            except ValueError:
                raise ValueError("Enter an approximate date and time in Malaysia time") from None
        exposures = inputs.choices(data["exposures"], tuple(playbooks.EXPOSURES), "exposure reports") or ["unknown"]
        if len(exposures) > 1 and {"none", "unknown"}.intersection(exposures):
            raise ValueError("Choose known exposure types or one unknown/no-exposure option")
        if investigation_id and (data.get("confirmed_exposure") is not True or exposures in (["none"], ["unknown"])):
            raise ValueError("Explicitly report which exposure occurred before escalating this investigation")
        symptoms = inputs.choices(data["symptoms"], tuple(playbooks.SYMPTOMS), "symptoms")
        resources = inputs.choices(data["resources"], tuple(playbooks.RESOURCES), "resources")
        selected = inputs.choice(data["category"], ("guided", *playbooks.PLAYBOOKS), "incident type")
        category = playbooks.categories(selected, exposures, symptoms)[0]
        now = int(time())

        def create(scope, workspace):
            workspace = _expire(workspace, now)
            assets = _references(data["asset_ids"], {asset.record_id for asset in workspace.assets}, "assets")
            findings = _references(data["finding_ids"], {item.record_id for item in workspace.findings}, "findings")
            origin = None
            if investigation_id:
                origin = workspace.investigations.get(investigation_id)
                if origin is None:
                    raise MissingRecord("Investigation is unavailable")
                # An earlier escalation stays idempotent even if its short-lived report expired.
                linked = next((item for item in workspace.recoveries.values() if item["investigation_id"] == investigation_id), None)
                if linked:
                    return workspace
                if not _is_active(origin, now):
                    raise MissingRecord("Investigation report expired or was removed")
                assets = list(dict.fromkeys([*assets, *origin["asset_ids"]]))
                if origin["finding_id"] and origin["finding_id"] not in findings:
                    findings = [*findings, origin["finding_id"]]
            identifiers(tuple(assets), "assets", 16)
            identifiers(tuple(findings), "findings", 10)
            existing = workspace.recoveries.get(case_id)
            # Old receipts used the selected type (or the first inferred type for guided reports).
            receipt_type = selected
            if existing and "selected_category" not in existing and selected == "guided":
                receipt_type = playbooks.signal_categories(exposures, symptoms)[0]
            receipt = fingerprint([receipt_type, sorted(assets), sorted(findings), exposures, symptoms, resources, occurred, investigation_id])
            if existing:
                if existing["receipt"] != receipt:
                    raise BusinessConflict("This request ID already belongs to a different incident")
                return workspace
            if len(workspace.recoveries) >= CASE_CAP:
                raise BusinessConflict("This workspace has reached its incident history limit")
            source = "investigation_escalation" if investigation_id else "business_report"
            runner = self._runner(scope, workspace)
            runner.run(actor, scope.business_id, ModuleRequest("recover", asset_ids=tuple(assets), parameters={
                "incident_id": case_id, "category": category, "source": source,
            }))
            activity = BusinessSecurityContextEngine(self.platform.access, workspace.business_repository(scope),
                                                     WorkspaceActivity(workspace)).load(actor, scope.business_id, tuple(assets)).activity
            details = {"id": case_id, "category": category, "selected_category": selected, "asset_ids": assets,
                       "exposures": exposures, "symptoms": symptoms, "resources": resources, "occurred": occurred or None,
                       "recorded_at": now_iso(), "investigation_id": investigation_id, "source": source, "receipt": receipt,
                       "assessment_ids": [], "history": [{"status": "open", "recorded_at": now_iso()}]}
            planned = recovery_plan(workspace, details, origin, now)
            related_by_topic = {}
            for finding in activity.findings:
                if finding.module_id == "secure" and (finding.asset_id is None or finding.asset_id in assets):
                    for topic in planned["secure_topics"]:
                        if finding.record_id in (f"adv-{topic}", f"{finding.source_ref}-{topic}"):
                            related_by_topic[topic] = finding.record_id
            related = list(related_by_topic.values())
            related = list(dict.fromkeys([*findings, *related]))[:12]
            incident = Incident(scope.business_id, case_id, playbooks.PLAYBOOKS[category].title, finding_ids=tuple(related))
            tasks = tuple(Action(scope.business_id, f"response-{case_id.removeprefix('incident-')}-{index}", step["title"],
                                 incident_id=case_id, instructions=step["text"]) for index, step in enumerate(planned["steps"], 1))
            return replace(workspace, incidents=(*workspace.incidents, incident), actions=(*workspace.actions, *tasks),
                           recoveries=workspace.recoveries | {case_id: details})

        return self.platform._change(actor, create)

    def update_incident(self, actor: str, case_id: str, data: object) -> "Workspace":
        identifier(case_id, "incident ID")
        data = inputs.fields(data, {"status"})
        status = IncidentStatus(inputs.choice(data["status"], tuple(item.value for item in IncidentStatus), "reported status"))

        def update(scope, workspace):
            detail = workspace.recoveries.get(case_id)
            incident = next((item for item in workspace.incidents if item.record_id == case_id), None)
            if not incident or not detail:
                raise MissingRecord("Incident is unavailable")
            if incident.status is status:
                return workspace
            if status is IncidentStatus.CLOSED and any(
                item.incident_id == case_id and item.status is not ActionStatus.DONE for item in workspace.actions
            ):
                raise BusinessConflict("Complete or review the open recovery checklist before reporting the incident closed")
            updated = detail | {"history": [*detail["history"], {"status": status.value, "recorded_at": now_iso()}]}
            return replace(workspace, incidents=tuple(replace(item, status=status) if item is incident else item for item in workspace.incidents),
                           recoveries=workspace.recoveries | {case_id: updated})

        return self.platform._change(actor, update)

    @staticmethod
    def track_reassessment(workspace: "Workspace", case_id: str, assessment_id: str) -> "Workspace":
        detail = workspace.recoveries.get(case_id)
        if detail is None:
            raise MissingRecord("Incident is unavailable")
        selected = detail | {"assessment_ids": [*detail["assessment_ids"], assessment_id]}
        return replace(workspace, recoveries=workspace.recoveries | {case_id: selected})

    @staticmethod
    def complete_action(workspace: "Workspace", action: Action) -> Action:
        case = workspace.recoveries[action.incident_id]
        tasks = [item for item in workspace.actions if item.incident_id == action.incident_id]
        plan = recovery_plan(workspace, case, workspace.investigations.get(case["investigation_id"]), int(time()))
        step = plan["steps"][tasks.index(action)]
        return replace(action, status=ActionStatus.DONE, title=step["title"], instructions=step["text"])

    def view(self, workspace: "Workspace") -> dict:
        now = int(time())
        investigations = []
        findings = {item.record_id: item for item in workspace.findings}
        asset_labels = {item.record_id: item.label for item in workspace.assets}
        incidents = {item.record_id: item for item in workspace.incidents}
        linked = {item["investigation_id"]: item["id"] for item in workspace.recoveries.values() if item["investigation_id"]}
        mfa = workspace.secure.get("issues", {}).get("mfa", {})
        for item in workspace.investigations.values():
            if _is_active(item, now):
                report = {key: value for key, value in item["report"].items() if key != "invoice_key"}
                contextual = None
                if item["kind"] == "message" and any(row["code"] == "secrets" for row in report["indicators"]) and (
                    mfa and (mfa["asset_id"] is None or mfa["asset_id"] in item["asset_ids"]) and control_state(mfa, now) == "open"
                ):
                    contextual = {"id": mfa["finding_id"], "recorded_at": mfa["updated"], "provenance": "self_reported",
                                  "reason": "Secure records a recent MFA gap for this scope. Ask the administrator to review sign-in alerts and prioritize the second sign-in step."}
                investigations.append({key: value for key, value in item.items() if key not in ("receipt", "receipt_version", "report")} | {
                    "report": report, "label": INVESTIGATION_LABELS[item["kind"]], "provenance": "observed from submitted fields",
                    "incident_id": linked.get(item["id"]), "workspace_follow_up": contextual,
                })
        recoveries = []
        for item in workspace.recoveries.values():
            incident = incidents[item["id"]]
            origin = workspace.investigations.get(item["investigation_id"])
            planned = recovery_plan(workspace, item, origin, now)
            current_tasks = (task for task in workspace.actions if task.incident_id == incident.record_id)
            tasks = []
            for index, task in enumerate(current_tasks):
                step = planned["steps"][index]
                done = task.status is ActionStatus.DONE
                title = task.title if done and task.instructions else step["title"]
                instructions = (task.instructions or task.title) if done else step["text"]
                tasks.append({"id": task.record_id, "status": task.status.value, "title": title, "instructions": instructions})
            planned["next_action"] = next((task["title"] for task in tasks if task["status"] != ActionStatus.DONE.value),
                                          "Review the reported case status")
            recoveries.append({key: value for key, value in item.items() if key != "receipt"} | {
                "title": incident.title, "status": incident.status.value, "plan": planned, "tasks": tasks,
                "investigation_available": bool(origin and _is_active(origin, now)),
                "related_findings": [describe_finding(workspace, findings[key], now) for key in incident.finding_ids if key in findings],
                "assets": [asset_labels[key] for key in item["asset_ids"] if key in asset_labels],
            })
        return {"investigations": investigations, "incidents": recoveries,
                "options": {"categories": {key: book.title for key, book in playbooks.PLAYBOOKS.items()},
                            "exposures": playbooks.EXPOSURES, "symptoms": playbooks.SYMPTOMS, "resources": playbooks.RESOURCES,
                            "immediate": playbooks.IMMEDIATE}}
