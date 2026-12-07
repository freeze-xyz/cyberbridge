"""Authenticated business operations shared by local and AWS transports."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
import hashlib
import json

from ..application import build_registry
from ..core.access import BusinessAccess, BusinessScope
from ..core.context import BusinessSecurityContextEngine
from ..core.models import Action, ActionStatus
from ..core.modules import ModuleRequest, ModuleRunner
from ..core.validation import identifier
from ..services.questionnaire import QUESTIONNAIRE_VERSION, QUESTIONS
from . import inputs
from .storage import Assessment, Conflict, PersistentBusinessRepository, Workspace, WorkspaceStore, workspace_json


class MissingRecord(LookupError):
    pass


class BusinessConflict(Conflict):
    """A conflicting request cannot be retried with the same inputs."""


class Platform:
    def __init__(self, store: WorkspaceStore, *, image_store=None, website_lab=None, pilot=None,
                 chat_ai: bool | None = None) -> None:
        from .assistant import WorkspaceAssistant
        from .chat_service import ChatService
        from .response_service import ResponseWorkspace
        from .secure_service import SecureWorkspace
        from .specialist_service import SpecialistService
        from .report_service import ReportService

        self.store = store
        self.repository = PersistentBusinessRepository(store)
        self.access = BusinessAccess(self.repository)
        self.registry = build_registry()
        self.secure = SecureWorkspace(self, image_store, website_lab)
        self.response = ResponseWorkspace(self)
        self.assistant = WorkspaceAssistant(self, pilot)
        self.specialists = SpecialistService(self)
        self.reports = ReportService(self)
        # Conversational AI needs its own switch (CB_CHAT_AI) on top of the pilot approval. None reads the environment.
        self.chat = ChatService(self, chat_ai)

    def scope(self, actor_id: str) -> BusinessScope | None:
        identifier(actor_id, "actor ID")
        member = self.store.membership(actor_id)
        return self.access.require(actor_id, member.business_id) if member is not None else None

    def current(self, actor_id: str) -> Workspace | None:
        scope = self.scope(actor_id)
        return self.store.load(scope).workspace if scope else None

    def onboard(self, actor_id: str, data: object) -> Workspace:
        current = self.current(actor_id)
        business_id = current.profile.business_id if current else f"business-{hashlib.sha256(actor_id.encode()).hexdigest()[:32]}"
        profile, details, assets = inputs.onboarding(data, business_id)
        if current is None:
            workspace = Workspace(profile, details, assets)
            try:
                self.store.create(BusinessScope(business_id, actor_id), workspace)
                return workspace
            except Conflict:
                current = self.current(actor_id)
        if current and current.profile == profile and current.onboarding == details:
            return current
        raise Conflict("A business profile already exists")

    def _change(self, actor_id: str, operation: Callable[[BusinessScope, Workspace], Workspace], *, save=None) -> Workspace:
        scope = self.scope(actor_id)
        if scope is None:
            raise MissingRecord("Finish business onboarding first")
        for _ in range(4):
            try:
                before = self.store.load(scope)
                changed = operation(scope, before.workspace)
                if changed is not before.workspace:
                    (save or self.store.save)(scope, before, changed)
                return changed
            except BusinessConflict:
                raise
            except Conflict:
                continue
        raise Conflict("The workspace is busy. Try the same request again.")

    def create_asset(self, actor_id: str, data: object) -> Workspace:
        data = inputs.fields(data, {"request_id", "label", "kind"}, {"locator", "importance"})
        asset_id = f"asset-{inputs.operation_id(data['request_id'])}"
        asset_fields = {key: value for key, value in data.items() if key != "request_id"}

        def add(scope: BusinessScope, workspace: Workspace) -> Workspace:
            record = inputs.asset(asset_fields, scope.business_id, asset_id)
            receipt_values = [record.label, record.kind, record.locator]
            if record.importance != "standard":
                receipt_values.append(record.importance)
            fingerprint = hashlib.sha256(json.dumps(receipt_values).encode()).hexdigest()
            receipt = workspace.asset_receipts.get(asset_id)
            if receipt is not None:
                if receipt != fingerprint:
                    raise BusinessConflict("This request ID was already used for a different asset")
                return workspace
            if len(workspace.assets) >= 100 or len(workspace.asset_receipts) >= 500:
                raise BusinessConflict("The workspace has reached its asset registration limit")
            workspace.business_repository(scope).add(scope, record)
            return replace(workspace, assets=(*workspace.assets, record),
                           asset_receipts=workspace.asset_receipts | {asset_id: fingerprint})

        return self._change(actor_id, add)

    def edit_asset(self, actor_id: str, asset_id: str, data: object) -> Workspace:
        def edit(scope: BusinessScope, workspace: Workspace) -> Workspace:
            record = inputs.asset(data, scope.business_id, asset_id)
            previous = next((asset for asset in workspace.assets if asset.record_id == asset_id), None)
            if previous is None:
                raise MissingRecord("Asset is unavailable")
            if record == previous:
                return workspace
            return replace(workspace, assets=tuple(record if asset == previous else asset for asset in workspace.assets))

        return self._change(actor_id, edit)

    def remove_asset(self, actor_id: str, asset_id: str) -> Workspace:
        identifier(asset_id, "asset ID")

        def remove(scope: BusinessScope, workspace: Workspace) -> Workspace:
            assets = tuple(asset for asset in workspace.assets if asset.record_id != asset_id)
            if len(assets) == len(workspace.assets):
                return workspace
            if any(finding.asset_id == asset_id for finding in workspace.findings):
                raise BusinessConflict("An existing finding references this asset")
            if any(asset_id in item["asset_ids"] for item in (*workspace.investigations.values(), *workspace.recoveries.values())):
                raise BusinessConflict("An investigation or incident references this asset")
            return replace(workspace, assets=assets)

        return self._change(actor_id, remove)

    def assess(self, actor_id: str, data: object) -> Workspace:
        assessment_id, answers = inputs.assessment(data)

        def assess(scope: BusinessScope, workspace: Workspace) -> Workspace:
            existing = next((item for item in workspace.assessments if item.assessment_id == assessment_id), None)
            if existing is not None:
                if existing.answers != answers:
                    raise BusinessConflict("This request ID was already used for different answers")
                return workspace
            if len(workspace.assessments) >= 100:
                raise BusinessConflict("The workspace has reached its assessment limit")
            snapshot_repo = workspace.business_repository(scope)
            engine = BusinessSecurityContextEngine(self.access, snapshot_repo)
            request = ModuleRequest("secure", parameters={"assessment_id": assessment_id, **answers})
            result = ModuleRunner(self.registry, engine, snapshot_repo).run(scope.actor_id, scope.business_id, request)
            actions = {action.record_id: action for action in workspace.actions}
            for finding in result.findings:
                snapshot_repo.add(scope, finding)
            by_id = {finding.record_id: finding for finding in result.findings}
            for question in QUESTIONS:
                finding = by_id.get(f"{assessment_id}-{question.key}")
                if finding is None:
                    continue
                action_id = f"review-{question.key}"
                previous = actions.get(action_id)
                status = previous.status if previous and previous.status is not ActionStatus.DONE else ActionStatus.OPEN
                actions[action_id] = Action(scope.business_id, action_id, question.action, status, finding_id=finding.record_id)
            recorded = Assessment(assessment_id, datetime.now(UTC).isoformat(), QUESTIONNAIRE_VERSION, answers)
            return replace(workspace, assessments=(*workspace.assessments, recorded),
                           findings=(*workspace.findings, *result.findings), actions=tuple(actions.values()))

        return self._change(actor_id, assess)

    def update_action(self, actor_id: str, action_id: str, data: object) -> Workspace:
        identifier(action_id, "action ID")
        data = inputs.fields(data, {"status"})
        status = ActionStatus(inputs.choice(data["status"], tuple(item.value for item in ActionStatus), "action status"))

        def update(scope: BusinessScope, workspace: Workspace) -> Workspace:
            current = next((action for action in workspace.actions if action.record_id == action_id), None)
            if current is None:
                raise MissingRecord("Action is unavailable")
            if current.status is status:
                return workspace
            if status is not ActionStatus.DONE and current.incident_id and any(
                incident.record_id == current.incident_id and incident.status.value == "closed" for incident in workspace.incidents
            ):
                raise BusinessConflict("Reopen the incident before changing a completed recovery task")
            secure_update = self.secure.action_changed(workspace, current, status)
            if secure_update is not None:
                return secure_update
            updated = (self.response.complete_action(workspace, current)
                       if current.incident_id in workspace.recoveries and status is ActionStatus.DONE
                       else replace(current, status=status))
            actions = tuple(updated if action is current else action for action in workspace.actions)
            return replace(workspace, actions=actions)

        return self._change(actor_id, update)


def present(workspace: Workspace | None) -> dict | None:
    if workspace is None:
        return None
    from .secure_service import workspace_rules

    result = json.loads(workspace_json(workspace))
    for internal in ("schema", "asset_receipts", "evidence", "investigations", "recoveries"):
        result.pop(internal)
    result.pop("conversations", None)
    result.pop("secure")
    result["finding_statuses"] = {item["finding_id"]: item["status"] for item in workspace.secure.get("issues", {}).values()}
    latest = workspace.assessments[-1] if workspace.assessments else None
    previous = workspace.assessments[-2] if len(workspace.assessments) > 1 else None
    rules = workspace_rules(workspace)
    adaptive = next((item for item in reversed(workspace.assessments) if item.questionnaire_version > 1), None)
    if not adaptive:
        coverage = {"answered": 0, "total": len(rules)}
    else:
        values = tuple(adaptive.answers.get(rule.key) for rule in rules)
        coverage = {"answered": sum(item in ("yes", "no") for item in values), "total": len(rules),
                    "unknown": values.count("unsure"), "not_applicable": values.count("not_applicable")}
        if None in values:
            coverage["pending"] = values.count(None)
    result["coverage"] = coverage
    if latest and latest.questionnaire_version == 1:
        result["coverage"] = {"answered": len(latest.answers), "total": len(QUESTIONS)}
        result["adaptive_coverage"] = coverage
    result["improvements"] = {
        "self_reported": [question.title for question in QUESTIONS if latest and previous
                          and latest.answers.get(question.key) == "yes"
                          and previous.answers.get(question.key) in ("no", "unsure")],
        "verified": [],
    }
    if latest and latest.questionnaire_version > 1:
        result["improvements"]["self_reported"] = [item["title"] for item in workspace.secure.get("issues", {}).values()
                                                    if item["status"] == "user_reported_resolved"]
    return result
