"""Deterministic, non-destructive response playbooks for user-reported events."""

from dataclasses import dataclass

CYBER999 = "https://www.cybersecurity.my/portal-main/services/cyber999-overview"
NSRC = "https://www.malaysia.gov.my/en/topics/hotline-nsrc-997"
JPDP = "https://www.pdp.gov.my/en/report-dbn/"

EXPOSURES = {"credentials": "Sign-in details were shared", "money": "Funds were sent or moved",
             "data": "Information may have been disclosed", "account": "An account may have been accessed",
             "files": "Files are inaccessible", "unknown": "Exposure is unknown", "none": "No exposure reported"}
SYMPTOMS = {"login": "Unexpected sign-in", "locked_out": "Unable to sign in", "site_change": "Unexpected website change",
            "data_shared": "Unexpected file sharing", "payment": "Changed payment details", "files_missing": "Files missing or unavailable",
            "encryption": "Unexpected encryption or ransom message"}
RESOURCES = {"admin": "Trusted administrator", "support": "IT or hosting support", "backup": "Known backup",
             "records": "Original messages or records"}


@dataclass(frozen=True, slots=True)
class Playbook:
    title: str
    contain: str
    preserve: str
    recover: str
    improve: str
    secure_topics: tuple[str, ...]


PLAYBOOKS = {
    "account": Playbook("Business email or account compromise",
        "Contact your trusted administrator or provider from a clean device to secure access and review active sessions.",
        "Keep the original message and record sign-in times, unexpected account changes and actions already taken.",
        "With your administrator, confirm access was restored and review forwarding rules, sign-in methods and connected apps.",
        "Reassess multifactor authentication, individual accounts and employee access in Secure.", ("mfa", "shared_accounts", "access")),
    "website": Playbook("Website compromise",
        "Ask your hosting provider to contain the affected site while keeping administrative access and evidence available.",
        "Record when changes appeared and ask the provider to preserve the logs and a snapshot before repairs.",
        "Work with the host to identify a clean recovery point and verify the site in a test environment before reopening it.",
        "Reassess website administration, updates and backup readiness in Secure.", ("website", "backups", "updates")),
    "data": Playbook("Potential customer data exposure",
        "Ask the authorized owner to restrict the affected sharing or access while preserving relevant records.",
        "Keep an access timeline, affected data categories and permission changes in an approved restricted location.",
        "Ask the responsible privacy lead or adviser to assess exposure, affected people and applicable notifications.",
        "Reassess handling of customer information, access and sharing in Secure.", ("customer_data", "access", "cloud_sharing")),
    "payment": Playbook("Suspicious payment or financial fraud",
        "Pause unverified payments. If funds were sent or moved, contact your bank immediately using an official number and call NSRC at 997.",
        "Keep the original invoice, transaction references, dates and communication in your own restricted records.",
        "Coordinate with the bank and independently confirm the request with the supplier using a previously trusted contact.",
        "Review who can approve payment changes, require a second approval and reassess account access in Secure.", ("mfa", "access")),
    "files": Playbook("Lost or inaccessible business files",
        "Stop using the affected location for new writes and contact the owner before changing permissions or saved copies.",
        "Keep the error message, approximate time and name of the affected system without copying sensitive documents.",
        "Ask your support provider to test a known backup in a separate location before restoring any business files.",
        "Reassess backups, recovery readiness and access in Secure.", ("backups", "access")),
    "ransomware": Playbook("Suspected ransomware",
        "Ask IT support to isolate affected devices from the network where safe. Avoid restarting, wiping or reconnecting them.",
        "Document affected systems and times. Let a qualified responder preserve logs and evidence before cleanup.",
        "With professional help, establish a clean recovery environment and validate backups before reconnecting services.",
        "Reassess update practices, access and tested backups in Secure.", ("updates", "access", "backups")),
}


def urgency(kind: str, exposures: list[str], symptoms: list[str]) -> tuple[str, str]:
    if "money" in exposures:
        return "urgent", "Funds were reported as sent or moved. Contact the bank immediately."
    if kind == "ransomware" or "encryption" in symptoms:
        return "urgent", "The report describes suspected ransomware or unexpected encryption. Seek specialist help promptly."
    if "data" in exposures or "data_shared" in symptoms:
        return "urgent", "Information may have been disclosed. Escalate promptly to the responsible privacy lead."
    if {"credentials", "account"}.intersection(exposures) or "locked_out" in symptoms or kind in ("account", "website"):
        return "high", "The report suggests a possible access issue. Contact a trusted administrator promptly."
    return "prompt", "Review the situation promptly and preserve what is known. Exposure may still be unknown."


def plan(kind: str, exposures: list[str], symptoms: list[str], resources: list[str]) -> dict:
    book = PLAYBOOKS[kind]
    level, reason = urgency(kind, exposures, symptoms)
    contains = book.contain
    if "money" in exposures and kind != "payment":
        contains = "Call your bank via an official number and NSRC at 997 immediately. Then follow the containment steps with your administrator."
    recovery = book.recover
    if kind in ("files", "ransomware", "website") and "backup" not in resources:
        recovery += " If a backup is unavailable or its safety is unknown, ask support to identify recovery options before making changes."
    escalation = [{"label": "Cyber999 incident reporting", "url": CYBER999}]
    if kind == "payment" or "money" in exposures:
        escalation.append({"label": "Malaysia National Scam Response Centre (997)", "url": NSRC})
    if kind == "data" or "data" in exposures or "data_shared" in symptoms:
        escalation.append({"label": "Malaysia Personal Data Protection Commissioner reporting", "url": JPDP})
    return {"urgency": level, "reason": reason,
            "steps": [{"phase": "Contain", "text": contains}, {"phase": "Preserve evidence", "text": book.preserve},
                      {"phase": "Recover", "text": recovery}],
            "improve": book.improve, "secure_topics": list(book.secure_topics), "reporting": escalation,
            "help": ("Seek a qualified incident responder or trusted provider for urgent or severe incidents." if level == "urgent"
                     else "Coordinate the response with your authorized administrator or IT provider.")}
