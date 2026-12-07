"""Secure lifecycle use cases. Demonstration results never enter the findings repository."""

from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from time import time
from typing import TYPE_CHECKING

from ..ai.screenshot_adapter import synthetic_fixture
from ..core.context import BusinessSecurityContextEngine
from ..core.models import Action, ActionStatus, Evidence
from ..core.modules import ModuleRequest, ModuleRunner
from ..core.validation import identifier
from ..services import adaptive, captures, web_assessment
from ..services.website_lab import MODES, WebsiteLab
from . import inputs
from .activity import WorkspaceActivity
from .service import BusinessConflict, MissingRecord
from .sqlite_store import ImageWrite, SQLiteStore
from .storage import Assessment, Workspace

if TYPE_CHECKING:
    from .service import Platform

CAPTURE_LIMIT = 12
STATES = {"work": "in_progress", "report_resolved": "user_reported_resolved",
          "reassess": "reassessment_required", "reopen": "reopened"}
PRIORITIES = {"critical": 0, "high": 1, "medium": 2, "low": 3, "informational": 4}


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _history(workspace: Workspace, issue: dict, source: str, now: str) -> list[dict]:
    return [*workspace.secure.get("history", []), {
        "title": issue["title"], "status": issue["status"], "source": source, "recorded_at": now,
        "finding_id": issue["finding_id"], "asset_id": issue["asset_id"], "priority": issue["priority"],
    }]


def _action_status(issue: str) -> ActionStatus:
    return {"in_progress": ActionStatus.IN_PROGRESS, "reassessment_required": ActionStatus.IN_PROGRESS,
            "user_reported_resolved": ActionStatus.DONE}.get(issue, ActionStatus.OPEN)


def _profile_platforms(workspace: Workspace) -> tuple[bool, bool]:
    platforms = workspace.onboarding.get("platforms", [])
    return "Website" in platforms, "Cloud storage" in platforms


def workspace_rules(workspace: Workspace):
    website, cloud = _profile_platforms(workspace)
    return adaptive.applicable_rules(workspace.assets, website=website, cloud=cloud)


def recommended_order(issues: dict, evidence_ids: set[str], website: dict | None = None) -> list[str]:
    """Apply prerequisites first, then urgency, evidence readiness and shorter work.
    Only an observation of the business's own website may raise the website action. Demonstration results never do."""
    active = {key: item for key, item in issues.items() if item["status"] != "user_reported_resolved"}
    observed_high = bool(web_assessment.may_prioritize(website) and any(item["priority"] == "high" for item in website["findings"]))
    def urgency(key):
        rank = PRIORITIES[active[key]["priority"]]
        return min(rank, PRIORITIES["high"]) if key == "website" and observed_high else rank
    waiting = sorted(active, key=lambda key: (urgency(key),
                     not any(item in evidence_ids for item in active[key]["evidence_ids"]),
                     adaptive.BY_KEY[key].effort != "Short setup or team review", key))
    ordered = []
    while waiting:
        ready = next((key for key in waiting if not set(adaptive.BY_KEY[key].depends_on).intersection(waiting)), waiting[0])
        waiting.remove(ready)
        ordered.append(active[ready]["action_id"])
    return ordered


def website_assessment(workspace: Workspace, latest: Assessment | None) -> dict | None:
    """Interpret stored controlled-target observations. Computed on read, so stored snapshots are unchanged."""
    website = next((asset for asset in workspace.assets if asset.kind.value == "website"), None)
    context = {"essential": bool(website and website.importance == "essential"), "sector": workspace.profile.sector}
    answer = latest.answers.get("website") if latest else None
    return web_assessment.assess_workspace(workspace.secure.get("website_checks", []), context, answer)


def website_guidance(assessment: dict) -> dict:
    """Attach website-check remediation to the business's website topic with its provenance kept explicit."""
    demo = not web_assessment.may_prioritize(assessment)
    return {"target": assessment["target"], "provenance": "controlled_demo" if demo else "observed",
            "label": ("From the controlled demonstration. These are practice results, not observations of your website."
                      if demo else "Observed on your registered website."),
            "steps": [{"check": item["check"], "remediation": item["remediation"], "owasp": [o["id"] for o in item["owasp"]]}
                      for item in assessment["findings"][:3]],
            "reassessment": assessment["comparison"]}


class SecureWorkspace:
    def __init__(self, platform: "Platform", images: SQLiteStore | None, lab: WebsiteLab | None) -> None:
        self.platform = platform
        self.images = images
        self.lab = lab

    def _workspace(self, actor: str) -> Workspace:
        workspace = self.platform.current(actor)
        if workspace is None:
            raise MissingRecord("Finish business onboarding first")
        return workspace

    def view(self, workspace: Workspace) -> dict:
        rules = workspace_rules(workspace)
        latest = next((item for item in reversed(workspace.assessments) if item.questionnaire_version == adaptive.VERSION), None)
        asset_labels = {item.record_id: item.label for item in workspace.assets}
        groups = []
        for rule in rules:
            asset = adaptive.affected_asset(rule, workspace.assets)
            groups.append({"key": rule.key, "title": rule.title, "prompt": rule.prompt, "asset": asset.label if asset else None})
        now = int(time())
        gallery = []
        for item in workspace.secure.get("captures", {}).values():
            record = {key: value for key, value in item.items() if key != "digest"}
            if record["status"] == "retained" and record["expires"] <= now:
                record["status"] = "expired"
            gallery.append(record)
        issues = workspace.secure.get("issues", {})
        retained = {item["id"] for item in gallery if item["status"] == "retained"}
        website = website_assessment(workspace, latest)
        return {"questionnaire": {"version": adaptive.VERSION, "questions": groups, "answers": adaptive.ANSWERS},
                "latest": {"answers": latest.answers, "recorded_at": latest.recorded_at} if latest else None,
                "issues": [item | {"asset_label": asset_labels.get(item["asset_id"]),
                                    "remediation": adaptive.remediation(adaptive.BY_KEY[item["key"]], workspace.onboarding)}
                           | ({"website_guidance": website_guidance(website)} if item["key"] == "website" and website else {})
                           for item in issues.values()],
                "action_order": recommended_order(issues, retained, website),
                "captures": gallery, "capture_guides": captures.CAPTURE_GUIDES, "capture_available": self.images is not None,
                "fixture_available": self.lab is not None, "website_checks": workspace.secure.get("website_checks", []),
                # Explicit status so a client never offers a check this deployment cannot run.
                "website_check": {"available": self.lab is not None,
                                  "scope": "controlled_demonstration" if self.lab is not None else "unavailable",
                                  "message": ("Checks run only against the built-in practice site. Your website is never scanned."
                                              if self.lab is not None else
                                              "Website checks are not available in this release. CyberBridge does not scan "
                                              "business websites. Use the Secure questions about your website instead.")},
                "website_assessment": website,
                "incident_options": [{"id": item.record_id, "title": item.title}
                                     for item in workspace.incidents if item.record_id in workspace.recoveries],
                "analysis_fixture": synthetic_fixture(), "history": workspace.secure.get("history", [])}

    def assess(self, actor: str, data: object) -> Workspace:
        data = inputs.fields(data, {"request_id", "answers"}, {"incident_id"})
        assessment_id = f"advanced-{inputs.operation_id(data['request_id'])}"
        incident_id = data.get("incident_id")
        if incident_id is not None:
            identifier(incident_id, "incident ID")

        def assess(scope, workspace):
            previous = next((item for item in workspace.assessments if item.assessment_id == assessment_id), None)
            if previous:
                if previous.answers != data["answers"] or previous.incident_id != incident_id:
                    raise BusinessConflict("This request ID already belongs to a different set of answers")
                return workspace
            if len(workspace.assessments) >= 100:
                raise BusinessConflict("The workspace has reached its assessment limit")
            if incident_id is not None and incident_id not in workspace.recoveries:
                raise MissingRecord("Incident is unavailable")
            website, cloud = _profile_platforms(workspace)
            rules = workspace_rules(workspace)
            supplied = inputs.fields(data["answers"], {item.key for item in rules})
            answers = {item.key: inputs.choice(supplied[item.key], adaptive.ANSWERS, "assessment answer") for item in rules}
            chosen = (adaptive.affected_asset(rule, workspace.assets) for rule in rules)
            asset_ids = tuple(dict.fromkeys(item.record_id for item in chosen if item is not None))
            repository = workspace.business_repository(scope)
            context = BusinessSecurityContextEngine(self.platform.access, repository, WorkspaceActivity(workspace))
            request = ModuleRequest("secure", asset_ids=asset_ids, parameters={
                "assessment_mode": "adaptive", "assessment_id": assessment_id,
                "profile_website": website, "profile_cloud": cloud, **answers,
            })
            checked = ModuleRunner(self.platform.registry, context, repository).run(actor, scope.business_id, request)
            result = self._apply(workspace, rules, answers, checked.findings, assessment_id, incident_id)
            if incident_id is not None:
                result = self.platform.response.track_reassessment(result, incident_id, assessment_id)
            return result

        return self.platform._change(actor, assess)

    @staticmethod
    def _apply(workspace, rules, answers, observations, assessment_id, incident_id=None):
        now = _now()
        issues = dict(workspace.secure.get("issues", {}))
        findings = {item.record_id: item for item in workspace.findings}
        observed = {item.record_id: item for item in observations}
        actions = {item.record_id: item for item in workspace.actions}
        history = list(workspace.secure.get("history", []))
        for rule in rules:
            key = rule.key
            old = issues.get(key)
            answer = answers[key]
            finding = observed.get(f"adv-{key}")
            if not old and not finding:
                continue
            if finding:
                asset = next((item for item in workspace.assets if item.record_id == finding.asset_id), None)
                _, reason = adaptive.priority(rule, asset, workspace.profile)
                status = ("reopened" if old and old["reported_fixed"] else old["status"]
                          if old and old["status"] in ("open", "in_progress", "reopened") else "open")
                evidence_ids = old["evidence_ids"] if old else []
                issues[key] = {"key": key, "title": rule.title, "finding_id": finding.record_id, "action_id": f"review-{key}",
                               "status": status, "reported_fixed": False, "asset_id": finding.asset_id,
                               "observed": finding.summary, "why": rule.why, "priority": finding.severity.value, "reason": reason,
                               "provenance": "self_reported", "evidence_ids": evidence_ids, "last_answer": answer,
                               "source_ref": assessment_id, "updated": now}
                findings[finding.record_id] = replace(finding, evidence_ids=tuple(evidence_ids))
            else:
                status = "user_reported_resolved" if answer == "yes" else "reassessment_required"
                issues[key] = old | {"status": status, "reported_fixed": answer == "yes" or old["reported_fixed"],
                                     "last_answer": answer, "updated": now}

            current = issues[key]
            action_id = current["action_id"]
            actions[action_id] = Action(workspace.profile.business_id, action_id, rule.action, _action_status(status),
                                        finding_id=current["finding_id"])
            if not old or any(old[field] != current[field] for field in ("status", "priority", "asset_id", "last_answer")):
                history.append({"title": rule.title, "finding_id": current["finding_id"], "status": status,
                                "source": "questionnaire", "assessment_id": assessment_id, "answer": answer,
                                "asset_id": current["asset_id"], "priority": current["priority"], "recorded_at": now})

        checked = Assessment(assessment_id, now, adaptive.VERSION, answers, incident_id)
        secure = workspace.secure | {"issues": issues, "history": history}
        return replace(workspace, secure=secure, assessments=(*workspace.assessments, checked),
                       findings=tuple(findings.values()), actions=tuple(actions.values()))

    @staticmethod
    def _update_issue(workspace: Workspace, issue: dict, status: str, source: str, **extra) -> Workspace:
        if issue["status"] == status and not extra:
            return workspace
        fixed = status == "user_reported_resolved" or status == "reassessment_required" and issue["reported_fixed"]
        now = _now()
        changed = issue | {"status": status, "reported_fixed": fixed, "updated": now, **extra}
        findings = tuple(replace(item, evidence_ids=tuple(changed["evidence_ids"])) if item.record_id == issue["finding_id"]
                         else item for item in workspace.findings)
        actions = tuple(replace(item, status=_action_status(status)) if item.record_id == issue["action_id"]
                        else item for item in workspace.actions)
        secure = workspace.secure | {"issues": workspace.secure["issues"] | {issue["key"]: changed},
                                     "history": _history(workspace, changed, source, now)}
        return replace(workspace, secure=secure, findings=findings, actions=actions)

    def action_changed(self, workspace: Workspace, action: Action, status: ActionStatus) -> Workspace | None:
        issue = next((item for item in workspace.secure.get("issues", {}).values()
                      if item["finding_id"] == action.finding_id), None)
        if issue is None:
            return None
        updated = {ActionStatus.OPEN: "reopened", ActionStatus.IN_PROGRESS: "in_progress",
                   ActionStatus.DONE: "user_reported_resolved"}[status]
        return self._update_issue(workspace, issue, updated, "action update")

    def change_state(self, actor: str, finding_id: str, data: object) -> Workspace:
        identifier(finding_id, "finding ID")
        data = inputs.fields(data, {"change"})
        status = STATES[inputs.choice(data["change"], tuple(STATES), "finding update")]

        def update(scope, workspace):
            issue = next((item for item in workspace.secure.get("issues", {}).values() if item["finding_id"] == finding_id), None)
            if not issue:
                raise MissingRecord("Finding is unavailable")
            return self._update_issue(workspace, issue, status, "business update")

        return self.platform._change(actor, update)

    def check_website(self, actor: str, data: object) -> Workspace:
        if self.lab is None:
            raise MissingRecord("Website checks are not available in this release. CyberBridge does not scan business websites.")
        data = inputs.fields(data, {"request_id", "profile", "authorized"})
        mode = inputs.choice(data["profile"], MODES, "demonstration profile")
        if data["authorized"] is not True:
            raise ValueError("Authorize checking the built-in demonstration site")
        check_id = f"web-{inputs.operation_id(data['request_id'])}"

        def existing(workspace):
            runs = workspace.secure.get("website_checks", [])
            item = next((run for run in runs if run["id"] == check_id), None)
            if item and item["profile"] != mode:
                raise BusinessConflict("This request ID already belongs to a different demonstration profile")
            if not item and len(runs) >= 30:
                raise BusinessConflict("The workspace has reached its demonstration history limit")
            return item

        current = self._workspace(actor)
        if existing(current):
            return current
        report = {"id": check_id, "profile": mode, "source": "controlled_demo_observation", "recorded_at": _now(),
                  "checks": self.lab.check(mode)}

        def save(scope, workspace):
            if existing(workspace):
                return workspace
            return replace(workspace, secure=workspace.secure | {
                "website_checks": [*workspace.secure.get("website_checks", []), report],
            })

        return self.platform._change(actor, save)

    def add_capture(self, actor: str, data: object) -> Workspace:
        if self.images is None:
            raise MissingRecord("Screenshot intake is available only on the development server")
        self._workspace(actor)
        data = inputs.fields(data, {"request_id", "category", "image", "redacted"}, {"finding_id"})
        category = inputs.choice(data["category"], tuple(captures.CAPTURE_GUIDES), "capture category")
        if data["redacted"] is not True:
            raise ValueError("Confirm that this is synthetic evidence with sensitive details removed")
        capture_id = f"image-{inputs.operation_id(data['request_id'])}"
        target = data.get("finding_id")
        if target is not None:
            identifier(target, "finding ID")
        clean = captures.clean(data["image"])
        digest = sha256(clean.content).hexdigest()
        now = int(time())
        expires = now + captures.RETENTION_SECONDS
        image = ImageWrite(capture_id, clean.content, expires)
        self.images.purge_evidence(now)

        def change(scope, workspace):
            gallery = workspace.secure.get("captures", {})
            existing = gallery.get(capture_id)
            if existing:
                if (existing["digest"], existing["category"], existing["finding_id"]) != (digest, category, target):
                    raise BusinessConflict("This request ID already belongs to a different capture")
                return workspace
            active = sum(item["status"] == "retained" and item["expires"] > now for item in gallery.values())
            if active >= CAPTURE_LIMIT or len(gallery) >= 100:
                raise BusinessConflict("The workspace has reached its screenshot evidence limit")
            issues = workspace.secure.get("issues", {})
            issue = next((item for item in issues.values() if item["finding_id"] == target), None)
            if target and not issue:
                raise MissingRecord("Finding is unavailable")
            if issue and len(issue["evidence_ids"]) >= 50:
                raise BusinessConflict("This finding has reached its evidence link limit")
            label = captures.CAPTURE_GUIDES[category]["label"]
            metadata = {"id": capture_id, "category": category, "label": label, "finding_id": target, "digest": digest,
                        "width": clean.width, "height": clean.height, "size": len(clean.content), "status": "retained",
                        "source": "user_submitted_screenshot", "recorded_at": _now(), "expires": expires}
            workspace = replace(workspace, evidence=(*workspace.evidence, Evidence(scope.business_id, capture_id, label, scope.actor_id)),
                                secure=workspace.secure | {"captures": gallery | {capture_id: metadata}})
            if issue:
                workspace = self._update_issue(workspace, issue, "reassessment_required", "screenshot submitted",
                                               evidence_ids=[*issue["evidence_ids"], capture_id])
            return workspace

        def save(scope, before, workspace):
            self.images.save_evidence(scope, before, workspace, image=image)

        return self.platform._change(actor, change, save=save)

    def download_capture(self, actor: str, capture_id: str) -> bytes:
        if self.images is None:
            raise MissingRecord("Screenshot evidence is unavailable")
        identifier(capture_id, "evidence ID")
        scope = self.platform.scope(actor)
        now = int(time())
        self.images.purge_evidence(now)
        content = self.images.evidence_image(scope, capture_id, now) if scope else None
        if content is None:
            raise MissingRecord("Screenshot evidence is unavailable")
        return content

    def delete_capture(self, actor: str, capture_id: str) -> Workspace:
        if self.images is None:
            raise MissingRecord("Screenshot evidence is unavailable")
        identifier(capture_id, "evidence ID")

        def change(scope, workspace):
            gallery = workspace.secure.get("captures", {})
            item = gallery.get(capture_id)
            if not item:
                raise MissingRecord("Screenshot evidence is unavailable")
            if item["status"] == "deleted":
                return workspace
            tombstone = {key: item[key] for key in ("id", "category", "label", "finding_id", "digest", "source", "recorded_at", "expires")}
            tombstone.update(status="deleted", deleted_at=_now())
            return replace(workspace, secure=workspace.secure | {"captures": gallery | {capture_id: tombstone}})

        def save(scope, before, workspace):
            self.images.save_evidence(scope, before, workspace, delete=capture_id)

        return self.platform._change(actor, change, save=save)
