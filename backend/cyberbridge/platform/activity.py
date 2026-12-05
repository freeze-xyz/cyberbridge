"""Relevant activity from one already-authorized workspace snapshot."""

from dataclasses import dataclass

from ..core.access import BusinessScope
from ..core.context import BusinessActivity, ContextUnavailable
from ..core.models import ActionStatus
from .storage import Workspace


@dataclass(frozen=True, slots=True)
class WorkspaceActivity:
    workspace: Workspace

    def activity(self, scope: BusinessScope, asset_ids: tuple[str, ...]) -> BusinessActivity:
        workspace = self.workspace
        if workspace.profile.business_id != scope.business_id:
            raise ContextUnavailable("A requested activity record is unavailable")
        selected = set(asset_ids)

        def relevant(assets: list | tuple) -> bool:
            return not selected or not assets or bool(selected.intersection(assets))

        findings = tuple(item for item in workspace.findings if relevant((item.asset_id,) if item.asset_id else ()))
        investigations = tuple({key: item[key] for key in ("id", "kind", "finding_id", "evidence_id", "recorded_at")}
                               for item in workspace.investigations.values() if relevant(item["asset_ids"]))
        incidents = tuple(item for item in workspace.incidents
                          if relevant(workspace.recoveries.get(item.record_id, {}).get("asset_ids", [])))
        finding_ids = {item.record_id for item in findings}
        incident_ids = {item.record_id for item in incidents}
        actions = tuple(item for item in workspace.actions if item.status is not ActionStatus.DONE and (
            item.incident_id in incident_ids or item.finding_id in finding_ids or not (item.incident_id or item.finding_id)
        ))
        return BusinessActivity(scope.business_id,
                                tuple({"id": item.assessment_id, "recorded_at": item.recorded_at,
                                       "answers": dict(item.answers), "incident_id": item.incident_id}
                                      for item in workspace.assessments[-8:]),
                                findings[-30:], investigations[-20:], incidents[-20:], actions[-30:],
                                tuple(dict(item) for item in workspace.secure.get("history", [])[-20:]))
