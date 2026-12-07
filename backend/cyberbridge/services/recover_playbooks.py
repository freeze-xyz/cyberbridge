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

# The same approved guidance is available to the form before any save.
IMMEDIATE = (
    {"id": "funds", "categories": (), "exposures": ("money",), "symptoms": (),
     "text": "If funds have moved, contact your bank immediately using an official number and call NSRC at 997."},
    {"id": "encryption", "categories": ("ransomware",), "exposures": (), "symptoms": ("encryption",),
     "text": "Ask IT support to isolate affected devices from the network where safe. Avoid restarting, wiping or reconnecting them."},
    {"id": "data", "categories": ("data",), "exposures": ("data",), "symptoms": ("data_shared",),
     "text": "Ask the authorized owner to restrict affected sharing, preserve records and contact the responsible privacy lead promptly."},
    {"id": "payment_change", "categories": ("payment",), "exposures": (), "symptoms": ("payment",),
     "text": "Pause unverified payments. Check changed instructions with the supplier using a contact you already trust."},
    {"id": "account", "categories": ("account",), "exposures": ("credentials", "account"), "symptoms": ("login", "locked_out"),
     "text": "From a clean device, change the password of the affected account and of any account that uses the same password, "
             "sign out all active sessions and turn on a second sign-in step. If someone else manages the account, ask them to do this now."},
)
# Bahasa Malaysia versions of the same code-owned immediate steps, keyed by rule ID.
IMMEDIATE_MS = {
    "funds": "Jika wang telah dipindahkan, hubungi bank anda dengan segera melalui nombor rasmi dan hubungi NSRC di talian 997.",
    "encryption": "Minta sokongan IT mengasingkan peranti yang terjejas daripada rangkaian jika selamat. "
                  "Jangan mulakan semula, padam atau sambungkan semula peranti tersebut.",
    "data": "Minta pemilik yang diberi kuasa menyekat perkongsian yang terjejas, simpan rekod dan segera hubungi ketua privasi yang bertanggungjawab.",
    "payment_change": "Tangguhkan bayaran yang belum disahkan. Semak arahan yang berubah dengan pembekal melalui nombor yang sudah anda percayai.",
    "account": "Menggunakan peranti yang selamat, tukar kata laluan akaun yang terjejas dan mana-mana akaun yang menggunakan kata laluan yang sama, "
               "log keluar semua sesi aktif dan aktifkan langkah log masuk kedua. Jika orang lain mengurus akaun itu, minta mereka melakukannya sekarang.",
}

SIGNALS = (
    ("ransomware", (), ("encryption",)), ("payment", ("money",), ("payment",)),
    ("data", ("data",), ("data_shared",)), ("website", (), ("site_change",)),
    ("account", ("credentials", "account"), ("login", "locked_out")), ("files", ("files",), ("files_missing",)),
)

STEP_TITLES = {
    "account": ("Secure the affected account", "Preserve account evidence", "Review restored access"),
    "website": ("Contain the affected website", "Preserve website evidence", "Check a clean recovery point"),
    "data": ("Restrict affected access", "Preserve the access timeline", "Review potential exposure"),
    "payment": ("Pause payment and contact your bank if funds moved", "Preserve payment records", "Confirm details with your supplier"),
    "files": ("Protect affected files", "Record the file issue", "Check recovery options"),
    "ransomware": ("Isolate affected devices", "Preserve incident evidence", "Validate recovery with support"),
}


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
        "From a clean device, change the affected password and any reused password, sign out active sessions and turn on a second "
        "sign-in step. If a trusted administrator or provider manages the account, ask them to secure access and review active sessions.",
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
    if kind == "data" or "data" in exposures or "data_shared" in symptoms:
        return "urgent", "Information may have been disclosed. Escalate promptly to the responsible privacy lead."
    if {"credentials", "account"}.intersection(exposures) or "locked_out" in symptoms or kind in ("account", "website"):
        return "high", "The report suggests a possible access issue. Contact a trusted administrator promptly."
    return "prompt", "Review the situation promptly and preserve what is known. Exposure may still be unknown."


def signal_categories(exposures: list[str], symptoms: list[str]) -> tuple[str, ...]:
    return tuple(key for key, exp, sym in SIGNALS if set(exp).intersection(exposures) or set(sym).intersection(symptoms))


def categories(requested: str, exposures: list[str], symptoms: list[str]) -> tuple[str, ...]:
    detected = signal_categories(exposures, symptoms)
    urgent = tuple(key for key in detected if key in ("ransomware", "data") or key == "payment" and "money" in exposures)
    if requested == "guided" and not detected:
        raise ValueError("Choose an incident type or select a symptom to get a response plan")
    # Exposed sign-in details outrank a payment change that has not moved money: the account can still be taken over.
    exposed = "account" in detected and bool({"credentials", "account"}.intersection(exposures))
    primary = urgent[0] if urgent else ("account" if exposed else detected[0]) if requested == "guided" else requested
    return tuple(dict.fromkeys((primary, *detected, *(() if requested == "guided" else (requested,)))))


def plan(kind: str, exposures: list[str], symptoms: list[str], resources: list[str], *, selected: str | None = None) -> dict:
    book = PLAYBOOKS[kind]
    level, reason = urgency(kind, exposures, symptoms)
    contains = book.contain
    related = categories(selected or kind, exposures, symptoms)
    matched = [rule for rule in IMMEDIATE if set(rule["categories"]).intersection(related)
               or set(rule["exposures"]).intersection(exposures) or set(rule["symptoms"]).intersection(symptoms)]
    first = [rule["text"] for rule in matched if rule["id"] in ("funds", "encryption", "data")
             and (rule["id"], kind) not in (("funds", "payment"), ("data", "data"))]
    if kind == "ransomware":
        contains = " ".join(first)
    elif first:
        contains = " ".join((*first, contains))
    if kind not in ("account", "ransomware") and "account" in related and {"credentials", "account"}.intersection(exposures):
        contains += " Ask a trusted administrator using a clean device to secure the affected account and revoke exposed sessions."
    recovery = book.recover
    if kind in ("files", "ransomware", "website") and "backup" not in resources:
        recovery += " If a backup is unavailable or its safety is unknown, ask support to identify recovery options before making changes."
    escalation = [{"label": "Cyber999 incident reporting", "url": CYBER999}]
    if "payment" in related:
        escalation.append({"label": "Malaysia National Scam Response Centre (997)", "url": NSRC})
    if "data" in related:
        escalation.append({"label": "Malaysia Personal Data Protection Commissioner reporting", "url": JPDP})
    phases = ("Contain", "Preserve evidence", "Recover")
    return {"urgency": level, "reason": reason,
            "immediate": [rule["text"] for rule in matched],
            "uncertainty": ("Several incident types may apply. Act on the urgent signals and ask a trusted responder to confirm scope."
                            if len(related) > 1 else "This plan is based on what your business reported. Confirm the scope with a trusted responder."),
            "steps": [{"phase": phase, "title": title, "text": detail}
                      for phase, title, detail in zip(phases, STEP_TITLES[kind], (contains, book.preserve, recovery), strict=True)],
            "improve": book.improve, "secure_topics": list(book.secure_topics), "reporting": escalation,
            "help": ("Seek a qualified incident responder or trusted provider for urgent or severe incidents." if level == "urgent"
                     else "Coordinate the response with your authorized administrator or IT provider.")}
