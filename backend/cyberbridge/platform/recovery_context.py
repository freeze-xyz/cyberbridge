"""Use scoped, current evidence to adapt a deterministic recovery plan."""

from datetime import datetime

from ..core.models import AssetKind, Finding
from ..services import recover_playbooks

CONTROL_MAX_AGE = 90 * 86_400


def control_state(issue: dict, now: int) -> str:
    if not issue:
        return "historical"
    updated = datetime.fromisoformat(issue["updated"]).timestamp()
    if not -1 < now - updated <= CONTROL_MAX_AGE:
        return "historical"
    if issue["status"] == "user_reported_resolved":
        return "reported_resolved"
    if issue["status"] == "reassessment_required":
        return "needs_reassessment"
    return "open"


def describe_finding(workspace, finding: Finding, now: int) -> dict:
    issue = next((item for item in workspace.secure.get("issues", {}).values()
                  if item["finding_id"] == finding.record_id), {})
    state = control_state(issue, now) if finding.module_id == "secure" else "historical"
    if finding.module_id == "verify" and any(
        report["finding_id"] == finding.record_id and report["state"] == "active" and report["expires_at"] > now
        for report in workspace.investigations.values()
    ):
        state = "observed_review"
    return {"id": finding.record_id, "summary": finding.summary, "provenance": finding.provenance.value,
            "recorded_at": finding.recorded_at.isoformat(), "updated_at": issue.get("updated"), "state": state}


def recovery_plan(workspace, case: dict, origin: dict | None, now: int) -> dict:
    selected = case.get("selected_category", case["category"])
    exposures, symptoms, resources = (case[key] for key in ("exposures", "symptoms", "resources"))
    kind, *secondary = recover_playbooks.categories(selected, exposures, symptoms)
    plan = recover_playbooks.plan(kind, exposures, symptoms, resources, selected=selected)
    context = []
    assets = {asset.record_id: asset for asset in workspace.assets if asset.record_id in case["asset_ids"]}
    contain, _, recover = plan["steps"]
    priority = "baseline"

    if kind == "account" or "account" in secondary and {"credentials", "account"}.intersection(exposures):
        issue = workspace.secure.get("issues", {}).get("mfa", {})
        if issue and (issue["asset_id"] is None or issue["asset_id"] in assets):
            state = control_state(issue, now)
            source = {"id": issue["finding_id"], "ref": "secure-findings", "recorded_at": issue["updated"],
                      "state": state, "provenance": "self_reported"}
            asset = assets.get(issue["asset_id"])
            provider = (asset.label if asset and asset.kind is AssetKind.EMAIL_SERVICE
                        and asset.label in ("Google Workspace", "Microsoft 365") else "the affected service")
            if state == "open":
                priority = "elevated"
                if kind == "account":
                    contain["title"] = "Secure the affected account, then enable MFA"
                contain["text"] += (f" After securing access and revoking unexpected sessions, ask your administrator to enable "
                                    f"MFA for affected users in {provider} before returning the account to normal use.")
                source["reason"] = "A recent Secure report identifies an unresolved MFA gap for this scope."
                plan["improve"] = "Reassess the affected account's MFA setup and access after containment."
            elif state == "reported_resolved":
                recover["title"] = "Review restored access and confirm MFA"
                recover["text"] += " Confirm the second sign-in step remains enabled during restoration."
                source["reason"] = "The business reported the earlier MFA gap resolved. Recheck the setting after restoration."
                plan["improve"] = "Confirm MFA remains enabled and review who has access during your next Secure assessment."
            else:
                recover["text"] += " Confirm the affected account's current MFA settings with the administrator."
                source["reason"] = "The earlier MFA finding needs a fresh check before it can guide a control change."
            context.append(source)

    if (kind == "payment" or "payment" in secondary) and origin and origin["kind"] == "invoice" and (
        origin["state"] == "active" and origin["expires_at"] > now
    ):
        report = origin["report"]
        changes = {row["field"] for row in report["comparison"] if row["state"] == "changed"}
        if changes.intersection(("bank", "account", "instructions")):
            priority = "elevated"
            if kind == "payment":
                contain["title"] = ("Contact your bank and verify changed details" if "money" in exposures
                                    else "Pause payment and verify changed supplier details")
            contain["text"] += (" Flag the changed payment fields in the saved review to the bank if funds moved. "
                                "Verify the instructions with the supplier through a previously trusted contact before another payment.")
            recover["text"] += (" Have a second authorized person match the confirmed details to the previous reference before releasing payment."
                                if report.get("reference_attested") else
                                " Establish a separately checked supplier reference before using either set of payment details.")
            context.append({"id": origin["evidence_id"], "ref": f'verify-case-{origin["id"]}', "recorded_at": origin["recorded_at"],
                            "state": "observed_review", "provenance": "observed",
                            "reason": "Verify observed differences in entered payment fields. The supplier and invoice still need confirmation."})
    if (kind == "data" or "data" in secondary) and workspace.profile.sector == "Healthcare and wellness":
        recover["text"] += " Ask the privacy lead to establish whether customer or patient information was involved."

    related_open = next((incident for incident in reversed(workspace.incidents)
                         if incident.status != "closed" and incident.record_id != case["id"]
                         and (other := workspace.recoveries.get(incident.record_id))
                         and other["category"] == kind and set(assets).intersection(other["asset_ids"])), None)
    if related_open:
        context.append({"id": related_open.record_id, "ref": f"recover-case-{related_open.record_id}",
                        "recorded_at": workspace.recoveries[related_open.record_id]["recorded_at"],
                        "state": "active_incident", "provenance": "self_reported",
                        "reason": "Another active report affects the same asset. Coordinate the checklists before repeating work."})
    steps = plan["steps"]
    return plan | {"context": context, "priority": priority, "response_category": kind,
                   "next_action": steps[0]["title"]}
