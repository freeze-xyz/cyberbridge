"""Rule-based AI receptionist: triage one message to the right CyberBridge service.

The message is classified with code-owned patterns and is never stored, logged, echoed or sent to a model.
Emergency guidance comes from the Recover playbook text and is always shown first.
"""
import re
from ..ai import guidance
from . import knowledge, recover_playbooks as playbooks

MAX_MESSAGE = 600
# Emergency signals checked before routing. Each maps to Recover playbook exposures/symptoms.
EMERGENCIES = (
    ("money", r"\b(?:sent|transferred|paid|moved|wired)\b.{0,40}\b(?:money|funds|payment|rm\s?\d|ringgit)|\balready paid\b|"
              r"\b(?:wang|duit)\b.{0,30}\b(?:dipindahkan|dihantar|dibayar)\b|\btelah (?:dibayar|bayar)\b", (("money",), ())),
    ("encryption", r"\b(?:ransom|encrypted|files? (?:are )?locked|cannot open (?:any|my) files|disulitkan|tebusan)\b", ((), ("encryption",))),
    ("account", r"\b(?:hacked|taken over|someone (?:logged|signed) in|locked out|cannot (?:log|sign) in|godam|digodam|terkunci)\b",
                (("account",), ("login",))),
    ("data", r"\b(?:data (?:leak|breach|exposed)|customer data (?:was )?(?:leaked|exposed|shared)|bocor|terdedah)\b",
             (("data",), ("data_shared",))),
)
INCIDENT_WORDS = (r"\b(?:incident|breach(?:ed)?|attack(?:ed)?|compromised|defaced|stolen|ransomware|insiden|diserang|dicuri|"
                  r"pencerobohan)\b")
# Topic codes used to pick knowledge articles. Matching is on words only.
TOPICS = (
    ("mfa", r"\b(?:mfa|2fa|two.factor|second sign.in|2.step|authenticator|pengesahan dua)\b"),
    ("secrets", r"\b(?:password|passcode|otp|one.time code|kata laluan)\b"),
    ("backups", r"\b(?:backup|restore|sandaran)\b"),
    ("updates", r"\b(?:update|patch|kemas kini)\b"),
    ("website", r"\b(?:website|https|ssl|certificate|laman web)\b"),
    ("cloud_sharing", r"\b(?:shared link|sharing|google drive|onedrive|sharepoint|dikongsi)\b"),
    ("sender_mismatch", r"\b(?:phishing|suspicious (?:email|message)|scam|fake|pancingan|penipuan)\b"),
    ("unexpected_host", r"\b(?:link|url|pautan)\b"),
    ("invoice_bank", r"\b(?:invoice|bank details|new account|supplier|invois|pembekal)\b"),
    ("shared_accounts", r"\b(?:shared? (?:one |a |the |an |our )?(?:login|account|password)s?|same login|log masuk dikongsi)\b"),
    ("site_change", r"\b(?:defaced|website (?:was |has been )?(?:changed|hacked|modified)|laman web (?:diubah|digodam))\b"),
    ("customer_data", r"\b(?:customer data|personal data|pdpa|data peribadi)\b"),
)
REPLIES = {
    "secure": ("Secure can check your current practices and give you prioritized steps.",
               "Secure boleh menyemak amalan semasa anda dan memberi langkah mengikut keutamaan."),
    "verify": ("Verify can review a message, invoice or link offline before you act on it.",
               "Verify boleh menyemak mesej, invois atau pautan secara luar talian sebelum anda bertindak."),
    "recover": ("Recover will guide you through containment, evidence and recovery steps.",
                "Recover akan membimbing anda melalui langkah kawalan, bukti dan pemulihan."),
    None: ("I can help with security settings, suspicious messages and incidents. Which one is closest?",
           "Saya boleh membantu dengan tetapan keselamatan, mesej mencurigakan dan insiden. Yang mana paling hampir?"),
}
URGENT_REPLY = ("This may be urgent. Follow the steps below now, then open Recover.",
                "Ini mungkin mendesak. Ikuti langkah di bawah sekarang, kemudian buka Recover.")
PAGES = {"secure": ("Start the security check", "secure"), "verify": ("Review a message", "verify"),
         "recover": ("Report an incident", "recover-new")}


def clean(message: object) -> str:
    if (type(message) is not str or len(message) > MAX_MESSAGE
            or any(not char.isprintable() and char not in "\n\r\t" for char in message)):
        raise ValueError(f"Enter a message of up to {MAX_MESSAGE} characters")
    text = " ".join(message.split()).casefold()
    if not text:
        raise ValueError("Enter a message")
    return text


def triage(message: object, locale: str, workspace) -> dict:
    text = clean(message)
    exposures, symptoms, signals = [], [], []
    for code, pattern, (exp, sym) in EMERGENCIES:
        if re.search(pattern, text):
            signals.append(code)
            exposures.extend(exp)
            symptoms.extend(sym)
    emergency = [rule["text"] for rule in playbooks.IMMEDIATE
                 if set(rule["exposures"]) & set(exposures) or set(rule["symptoms"]) & set(symptoms)]
    topics = [code for code, pattern in TOPICS if re.search(pattern, text)]
    incident = bool(re.search(INCIDENT_WORDS, text))
    route = "recover" if emergency or incident else guidance.route_question(text, "auto", "auto")
    articles = knowledge.for_codes([*exposures, *symptoms, *topics], limit=3, urgent_first=bool(emergency or incident))
    if not emergency and not incident and articles and route in (None, "recover"):
        # Without an incident word, a prevention question ("test our backup restore") belongs to its article's service.
        route = articles[0].module
    summary = _workspace_summary(workspace)
    label, page = PAGES.get(route, ("Choose a service", "services"))
    if route == "recover" and summary["open_cases"] and not emergency:
        label, page = "Continue your open incident", f"recover-case-{summary['latest_case']}"
    elif route == "secure" and summary["open_findings"]:
        label, page = "Review your open findings", "secure-findings"
    return {
        "route": route, "urgent": bool(emergency), "signals": signals, "emergency": emergency,
        "reply": guidance.translate(URGENT_REPLY if emergency else REPLIES[route], locale),
        "next": {"label": label, "page": page},
        "articles": [knowledge.present(article, locale) for article in articles],
        "topics": topics, "workspace": {key: value for key, value in summary.items() if key != "latest_case"},
        "provenance": "rule_based", "stored": False,
    }


def _workspace_summary(workspace) -> dict:
    if workspace is None:
        return {"open_cases": 0, "open_findings": 0, "active_reviews": 0, "latest_case": None}
    open_cases = [item for item in workspace.incidents if item.status.value != "closed" and item.record_id in workspace.recoveries]
    findings = [item for item in workspace.secure.get("issues", {}).values()
                if item.get("status") in ("open", "in_progress", "reopened", "reassessment_required")]
    reviews = [item for item in workspace.investigations.values() if item.get("state") == "active"]
    return {"open_cases": len(open_cases), "open_findings": len(findings), "active_reviews": len(reviews),
            "latest_case": open_cases[-1].record_id if open_cases else None}
