"""Business security report for the caller's own workspace.

Built from the existing Secure and Response views, so provenance and redaction rules carry over. The report holds
no raw evidence, message text, invoice fields, identity tokens or other businesses' data, and never states that a
finding is independently verified.
"""
from datetime import UTC, datetime
from ..ai import intelligence
from ..services import knowledge
from . import inputs
from .service import MissingRecord, present

VERSION = 1
DISCLAIMER = ("Self-reported answers describe what your business told CyberBridge. Observed items come from submitted fields or "
              "controlled checks. Nothing in this report has been independently verified, and it is not an audit or penetration test.")


class ReportService:
    def __init__(self, platform) -> None:
        self.platform = platform

    def summary(self, actor: str, data: object = None) -> dict:
        scope = self.platform.scope(actor)
        if scope is None:
            raise MissingRecord("Finish business onboarding first")
        locale = "en"
        if data is not None:
            locale = inputs.choice(inputs.fields(data, set(), {"locale"}).get("locale", "en"), ("en", "ms"), "language")
        workspace = self.platform.store.load(scope).workspace
        return build(workspace, self.platform.secure.view(workspace), self.platform.response.view(workspace), locale)


def build(workspace, secure: dict, response: dict, locale: str = "en") -> dict:
    overview = present(workspace)
    issues = [item for item in secure["issues"] if item["status"] != "user_reported_resolved"]
    by_priority = {}
    for item in issues:
        by_priority[item["priority"]] = by_priority.get(item["priority"], 0) + 1
    actions = {}
    for action in workspace.actions:
        actions[action.status.value] = actions.get(action.status.value, 0) + 1
    incidents = response["incidents"]
    codes = [item["key"] for item in issues]
    codes += [row["code"] for item in response["investigations"] for row in item["report"].get("indicators", [])]
    codes += [code for item in incidents for code in (item["category"], *item["exposures"], *item["symptoms"])]
    website = secure.get("website_assessment")
    ranked, links = intelligence.priorities(workspace), intelligence.connections(workspace)
    return {
        "report": {"version": VERSION, "generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "locale": locale,
                   "business": workspace.profile.display_name, "sector": workspace.profile.sector, "disclaimer": DISCLAIMER},
        "summary": {"assets": len(workspace.assets), "coverage": overview["coverage"], "open_findings": by_priority,
                    "actions": actions, "active_reviews": len(response["investigations"]),
                    "incidents": {status: sum(1 for item in incidents if item["status"] == status)
                                  for status in ("open", "contained", "closed")}},
        "executive_summary": intelligence.executive_summary(workspace, ranked, links),
        "priorities": ranked,
        "connections": links,
        "secure": [{"title": item["title"], "priority": item["priority"], "status": item["status"], "provenance": "self_reported",
                    "asset": item.get("asset_label"), "steps": item["remediation"]["steps"][:3], "confirm": item["remediation"]["confirm"]}
                   for item in issues],
        "improvements": overview["improvements"],
        "website": None if not website else {
            "target": website["target"], "label": intelligence.website_note(workspace)["label"], "score": website["score"],
            "band": website["band"], "confidence": website["confidence"], "statement": website["statement"],
            "findings": [{"check": item["check"], "priority": item["priority"], "owasp": [o["id"] for o in item["owasp"]],
                          "remediation": item["remediation"]} for item in website["findings"][:5]],
            "comparison": website["comparison"]},
        "verify": [{"label": item["label"], "recorded_at": item["recorded_at"], "provenance": item["provenance"],
                    "indicators": [row["title"] for row in item["report"].get("indicators", [])]}
                   for item in response["investigations"]],
        "recover": [{"title": item["title"], "status": item["status"], "urgency": item["plan"]["urgency"],
                     "next_action": item["plan"]["next_action"],
                     "progress": {"done": sum(1 for task in item["tasks"] if task["status"] == "done"), "total": len(item["tasks"])},
                     "reporting": item["plan"]["reporting"]} for item in incidents],
        "articles": [knowledge.present(article, locale) for article in knowledge.for_codes(codes, limit=5)],
    }
