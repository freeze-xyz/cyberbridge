"""Code-owned cross-module reasoning over one authorized workspace. No model is involved.

Connections link records from Secure, Verify and Recover when a reviewed rule applies, such as a reported MFA gap
together with a phishing review or an account incident. Priorities rank the next actions: emergencies first, then
connected risks, then high-priority findings. Every item cites its records and their provenance and never marks
anything verified.
"""
from ..services import knowledge, web_assessment

ACTIVE_ISSUE = ("open", "in_progress", "reopened", "reassessment_required")
RANK = {"urgent": 0, "high": 1, "medium": 2, "low": 3, "informational": 4, "critical": 0}
# (id, secure topics, verify codes, recover codes, priority, statement, first step)
RULES = (
    ("account-takeover-path", {"mfa"}, {"secrets", "embedded_credentials", "sender_mismatch", "impersonation"},
     {"account", "credentials", "login", "locked_out"}, "high",
     "Requests for sign-in details plus no second sign-in step make an account takeover more likely.",
     "Turn on a second sign-in step for email and admin accounts first."),
    ("shared-login-exposure", {"shared_accounts", "access"}, {"secrets"}, {"account", "credentials"}, "medium",
     "Shared or unreviewed logins make it harder to contain an exposed password.",
     "Give each person their own account and remove access that is no longer needed."),
    ("ransomware-recovery-gap", {"backups"}, set(), {"ransomware", "encryption", "files", "files_missing"}, "high",
     "Without tested backups, recovering encrypted or missing files depends on outside help.",
     "Test a restore from an offline backup before you need it."),
    ("payment-change-fraud", set(), {"invoice_bank", "invoice_account", "invoice_instructions", "invoice_amount", "payment"},
     {"payment", "money"}, "high",
     "Changed payment details in a review and a reported payment issue point to the same fraud pattern.",
     "Pause the payment and confirm details with the supplier using a contact you already trust."),
    ("data-sharing-exposure", {"cloud_sharing", "customer_data"}, set(), {"data", "data_shared"}, "high",
     "Open sharing settings increase the impact of a reported data exposure.",
     "Restrict external sharing and review who can see customer information."),
    ("website-change", {"website", "updates"}, set(), {"site_change", "website"}, "medium",
     "Out-of-date website software and a reported site change may be related.",
     "Ask your host to contain the site, then update and restore from a clean point."),
)


REQUIRES_SECURE = {"shared-login-exposure", "ransomware-recovery-gap", "data-sharing-exposure", "website-change"}


def signals(workspace) -> dict:
    secure = {}
    for issue in workspace.secure.get("issues", {}).values():
        if issue.get("status") in ACTIVE_ISSUE:
            secure[issue["key"]] = {"id": issue["finding_id"], "kind": "secure_issue", "source_provenance": "self_reported",
                                    "priority": issue.get("priority", "medium")}
    verify = {}
    for item in workspace.investigations.values():
        if item.get("state") == "active":
            for row in item.get("report", {}).get("indicators", []):
                verify.setdefault(row["code"], {"id": item["id"], "kind": "investigation", "source_provenance": "observed"})
    recover = {}
    open_cases = {incident.record_id for incident in workspace.incidents if incident.status.value != "closed"}
    for item in workspace.recoveries.values():
        if item["id"] in open_cases:
            for code in (item["category"], *item["exposures"], *item["symptoms"]):
                recover.setdefault(code, {"id": item["id"], "kind": "incident", "source_provenance": "user_reported"})
    return {"secure": secure, "verify": verify, "recover": recover}


def connections(workspace) -> list[dict]:
    return connections_from(signals(workspace))


def connections_from(found: dict) -> list[dict]:
    """Apply the rules to {"secure": {code: ref}, "verify": {...}, "recover": {...}}. Used for offline evaluation."""
    result = []
    for rule_id, secure, verify, recover, priority, statement, step in RULES:
        groups = [[found["secure"][key] for key in sorted(secure & set(found["secure"]))],
                  [found["verify"][key] for key in sorted(verify & set(found["verify"]))],
                  [found["recover"][key] for key in sorted(recover & set(found["recover"]))]]
        present = [group for group in groups if group]
        if len(present) < 2:  # A connection needs evidence from at least two services.
            continue
        if secure and rule_id in REQUIRES_SECURE and not groups[0]:
            continue  # These rules describe a Secure gap, so they need that gap to be reported.
        evidence = list({ref["id"]: {key: ref[key] for key in ("id", "kind", "source_provenance")}
                         for group in present for ref in group}.values())
        codes = sorted(secure | verify | recover)
        result.append({"id": rule_id, "priority": priority, "statement": statement, "first_step": step,
                       "topics": sorted(secure & set(found["secure"])),
                       "modules": [name for name, group in zip(("secure", "verify", "recover"), groups) if group],
                       "evidence": evidence, "uncertainty": "limited", "provenance": "rule_based",
                       "articles": [article.id for article in knowledge.for_codes(codes, limit=2)]})
    return sorted(result, key=lambda item: (RANK[item["priority"]], item["id"]))


# Plain-language actions for each Secure topic. Used instead of internal keys in every recommendation.
ACTIONS = {
    "mfa": "Turn on a second sign-in step for email and admin accounts",
    "shared_accounts": "Give each person their own work account",
    "access": "Review staff access and remove what is no longer needed",
    "customer_data": "Keep customer information only where needed and limit who can see it",
    "cloud_sharing": "Review files shared outside the business",
    "backups": "Back up important data and test a restore",
    "website": "Update your website software and review who can administer it",
    "updates": "Turn on security updates for devices and business apps",
}
TOPIC_NAMES = {"mfa": "multi-factor authentication", "shared_accounts": "individual employee accounts", "access": "employee access",
               "customer_data": "customer information", "cloud_sharing": "cloud sharing", "backups": "backup readiness",
               "website": "website protection", "updates": "software updates"}


def _ref(item: dict) -> dict:
    return {key: item[key] for key in ("id", "kind", "source_provenance")}


def priorities(workspace, limit: int = 6) -> list[dict]:
    """Ranked, de-duplicated next actions. Each cites its evidence and explains its position.
    A Secure gap covered by a cross-service connection is merged into that connection, not listed twice."""
    items = []
    for case in workspace.recoveries.values():
        incident = next((item for item in workspace.incidents if item.record_id == case["id"]), None)
        if incident and incident.status.value == "open":
            items.append({"rank": 0, "title": f"Contain the reported incident: {incident.title.lower()}",
                          "reason": "Your business reported an open incident. Follow its containment steps first.",
                          "target": f"recover-case-{case['id']}", "topics": [], "articles": [],
                          "evidence": [{"id": case["id"], "kind": "incident", "source_provenance": "user_reported"}]})
    covered = set()
    for link in connections(workspace):
        fresh = [topic for topic in link["topics"] if topic not in covered]
        if link["topics"] and not fresh:
            continue  # Every Secure gap it would fix already has a recommendation.
        covered.update(link["topics"])
        items.append({"rank": RANK[link["priority"]] + 0.5, "title": link["first_step"].rstrip("."), "reason": link["statement"],
                      "target": "secure-findings" if "secure" in link["modules"] else "recover", "topics": link["topics"],
                      "articles": link["articles"], "evidence": link["evidence"]})
    for key, issue in signals(workspace)["secure"].items():
        if key in covered or key not in ACTIONS:
            continue
        items.append({"rank": RANK.get(issue["priority"], 2) + 1, "title": ACTIONS[key],
                      "reason": f"Your self-assessment reports a gap in {TOPIC_NAMES[key]}.", "target": "secure-findings",
                      "topics": [key], "articles": [article.id for article in knowledge.for_codes([key], limit=1)],
                      "evidence": [_ref(issue)]})
    ranked = sorted(items, key=lambda entry: (entry["rank"], entry["title"]))
    return [{key: value for key, value in item.items() if key != "rank"} for item in ranked[:limit]]


def executive_summary(workspace, priorities_list: list[dict], connections_list: list[dict]) -> dict:
    """A short, code-owned overview for the top of the report. Counts only, with provenance stated."""
    gaps = signals(workspace)["secure"]
    open_cases = sum(1 for incident in workspace.incidents if incident.status.value != "closed" and incident.record_id in workspace.recoveries)
    reviews = sum(1 for item in workspace.investigations.values() if item.get("state") == "active")
    high = sum(1 for item in gaps.values() if item.get("priority") in ("high", "critical"))
    if open_cases:
        headline = "Act on the open incident first, then close the gaps that made it more likely."
    elif connections_list:
        headline = "Several reported weaknesses are connected. Fixing the first action below reduces more than one risk."
    elif gaps:
        headline = "No incident is open. Work through the reported gaps in the order below."
    else:
        headline = "No open gaps or incidents are recorded. Reassess regularly to keep this current."
    points = [f"{len(gaps)} open self-reported gap{'s' if len(gaps) != 1 else ''}" + (f", {high} high priority" if high else ""),
              f"{reviews} active Verify review{'s' if reviews != 1 else ''} with observed indicators",
              f"{open_cases} open or contained incident{'s' if open_cases != 1 else ''} reported by your business",
              f"{len(connections_list)} connection{'s' if len(connections_list) != 1 else ''} between services"]
    return {"headline": headline, "points": points, "first_action": priorities_list[0]["title"] if priorities_list else None,
            "basis": "Based on self-reported answers, submitted fields and incidents your business reported. Not independently verified."}


def website_note(workspace) -> dict | None:
    runs = workspace.secure.get("website_checks", [])
    if not runs:
        return None
    result = web_assessment.assess_workspace(runs, {}, None)
    return {"target": result["target"], "may_prioritize": result["may_prioritize"],
            "label": ("Practice website results. They teach the checks but are not observations of your website."
                      if not result["may_prioritize"] else "Observed on your registered website.")}
