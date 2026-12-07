"""Bounded, offline observations. No input can cause a request to another system."""

from ipaddress import ip_address
import re
from urllib.parse import urlsplit

KINDS = ("message", "invoice", "url")
URLS = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
DOMAIN = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", re.ASCII)
AMOUNT = re.compile(r"\d{1,9}(?:\.\d{1,2})?", re.ASCII)
REFERENCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._/-]{0,63}", re.ASCII)
SEPARATOR = re.compile(r"[\x00-\x20\x7f]")


def plain(value: object, label: str, limit: int, *, multiline: bool = False) -> str:
    if not isinstance(value, str) or len(value) > limit or not all(
        character.isprintable() or multiline and character in "\n\r\t" for character in value
    ):
        raise ValueError(f"Use up to {limit} characters of plain text for {label}")
    return value.strip()


def _fields(value: object, required: set[str], optional: set[str] = frozenset()) -> dict:
    if type(value) is not dict or not required <= value.keys() or value.keys() - required - optional:
        raise ValueError("Check the fields for this investigation")
    return value


def _indicator(code: str, title: str, evidence: str) -> dict:
    return {"code": code, "title": title, "evidence": evidence}


def _domain(host: str) -> str:
    canonical = host.rstrip(".").encode("idna").decode("ascii").lower()
    if not canonical or len(canonical) > 253 or not all(DOMAIN.fullmatch(part) for part in canonical.split(".")):
        raise ValueError("Invalid hostname")
    return canonical


def _trusted(value: object) -> str:
    host = plain(value, "known domain", 253)
    if not host:
        return ""
    if "." not in host or SEPARATOR.search(host):
        raise ValueError("Enter a known domain, such as supplier.example, without a link or path")
    try:
        return _domain(host)
    except ValueError:
        raise ValueError("Enter a known domain, such as supplier.example, without a link or path") from None


def _matches(host: str, expected: str) -> bool:
    return host == expected or host.endswith("." + expected)


def inspect_url(value: object, known_domain: str = "") -> dict:
    address = plain(value, "URL", 2048)
    indicators = []
    host = None
    try:
        if (not address or SEPARATOR.search(address) or "\\" in address
                or re.match(r"^(?:javascript|data|file|mailto|ftp):", address, re.IGNORECASE)):
            raise ValueError
        parts = urlsplit(address if "://" in address else f"//{address}")
        scheme = parts.scheme.lower()
        if scheme and scheme not in ("http", "https") or not parts.hostname:
            raise ValueError
        port = parts.port
        original = parts.hostname
        try:
            numeric = ip_address(original)
        except ValueError:
            numeric = None
        host = str(numeric) if numeric else _domain(original)
    except ValueError:
        return {"host": None, "state": "unsupported", "indicators": [
            _indicator("unsupported_url", "URL structure is unclear", "The submitted text could not be read as a supported web address."),
        ]}

    def note(code, title, evidence):
        indicators.append(_indicator(code, title, evidence))

    if parts.username is not None or parts.password is not None:
        note("embedded_credentials", "User information before the hostname", "The address contains a user-information section. Its contents were discarded.")
    if not original.isascii() or any(label.startswith("xn--") for label in host.split(".")):
        note("international_name", "Internationalized hostname", "The hostname uses international characters or their encoded representation. Compare it with your known domain.")
    if numeric:
        note("numeric_host", "Numeric network address", "The host is an IP address. Ownership and trust are unknown.")
    if known_domain and not _matches(host, known_domain):
        if known_domain in host:
            note("misleading_label", "Known name appears inside an unrelated hostname", "The known domain is text within the host, rather than its hostname suffix.")
        else:
            note("unexpected_host", "Different from the known domain", "The hostname does not match the domain you supplied or one of its subdomains.")
    if not numeric and len(host.split(".")) >= 5:
        note("long_host", "Many hostname levels", "The address has five or more hostname labels. Review the hostname from right to left.")
    if port is not None and port not in (80, 443):
        note("unusual_port", "Unusual web port", "The address specifies a port other than 80 or 443.")
    if scheme == "http":
        note("plain_http", "Plain HTTP was specified", "The typed address requests HTTP. Any upgrade behavior is unknown.")
    if len(parts.query) > 160 or re.search(r"%[0-9a-fA-F]{2}.*%[0-9a-fA-F]{2}.*%[0-9a-fA-F]{2}", parts.path):
        note("complex_path", "Complex path or query", "The address contains repeated encoding in its path or an unusually long query. Query values were discarded.")
    return {"host": host, "state": "observed", "indicators": indicators}


def url_report(data: object) -> dict:
    data = _fields(data, {"url"}, {"trusted_domain"})
    expected = _trusted(data.get("trusted_domain", ""))
    result = inspect_url(data["url"], expected)
    return {"comparison": {"Parsed hostname": result["host"], "Known hostname": expected or None},
            "indicators": result["indicators"],
            "limitations": ["This is a structure review. The destination, reputation, redirects and page content were not checked.",
                            "A domain match or an empty indicator list cannot establish safety."],
            "actions": ["Open the service from a saved bookmark or a known address typed separately.",
                        "Confirm unexpected requests through contact details you already trust."]}


LEGACY_WORDING = (
    ("urgency", r"\b(?:urgent|immediate(?:ly)?|act now|today only|suspend(?:ed|sion)?)\b", "Urgent or threatening language"),
    ("impersonation", r"\b(?:on behalf of|executive office|finance director|support team|keep this confidential)\b", "Claim of authority or confidentiality"),
    ("secrets", r"\b(?:passwords?|recovery codes?|one.time codes?|login codes?|security codes?|api keys?)\b", "Authentication-sensitive terms mentioned"),
    ("payment", r"\b(?:bank account|payment details|wire transfer|payment instructions|new account|updated beneficiary)\b", "Payment or account instructions mentioned"),
)

CLAUSES = re.compile(r"[.!?;\r\n]+|\b(?:but|however|tetapi|namun)\b", re.IGNORECASE)
NEGATED = re.compile(r"\b(?:never|do not|don['’]t|won['’]t|will not|no need to|jangan|usah|tidak (?:akan|perlu)|dilarang)\b")
ROUTINE = re.compile(r"\b(?:we sent you|(?:was|were|has been) sent|already confirmed|unchanged|routine reminder|"
                     r"tidak berubah|telah disahkan|peringatan biasa|kami telah menghantar)\b")
SECRET_TERMS = re.compile(r"\b(?:passwords?|recovery codes?|one[- ]time (?:codes?|passwords?)|login codes?|security codes?|"
                          r"api keys?|otp|kata laluan|kod (?:pengesahan|sekali guna|pemulihan|keselamatan))\b")
REQUEST = re.compile(r"\b(?:send|share|provide|reply with|enter|disclose|submit|asking for|request(?:s|ed)?|"
                     r"hantar(?:kan)?|kongsi(?:kan)?|beri(?:kan)?|masukkan|dedahkan|balas dengan|permintaan|meminta)\b")
PAYMENT_TERMS = re.compile(r"\b(?:bank accounts?|payment (?:details|instructions)|wire transfer|beneficiar(?:y|ies)|"
                           r"akaun bank|nombor akaun|butiran bayaran|arahan bayaran|penerima bayaran)\b")
PAYMENT_CHANGE = re.compile(r"\b(?:updat(?:e|ed)|chang(?:e|ed)|replac(?:e|ed)|new|baharu|baru|ditukar|tukar|"
                            r"kemas kini|dikemas kini|ubah|berubah|gantikan)\b")
PAYMENT_ACCOUNT = re.compile(r"\b(?:new account|akaun (?:baharu|baru))\b")
URGENCY = re.compile(r"\b(?:urgent|immediate(?:ly)?|act now|today only|suspend(?:ed|sion)?|"
                     r"segera|serta[- ]merta|hari ini sahaja|disekat|digantung)\b")
PRESSURE = re.compile(r"\b(?:act now|today only|will be suspended|hari ini sahaja|akaun akan (?:disekat|digantung))\b")
AUTHORITY = re.compile(r"\b(?:on behalf of|finance director|executive office|support team|keep this confidential|"
                       r"bagi pihak|pengarah kewangan|pejabat pengurusan|pasukan sokongan|rahsiakan)\b")


def _wording_indicators(subject: str, message: str, structural: bool) -> list[dict]:
    positive = {}
    for name, value in (("subject", subject), ("message", message)):
        for clause in CLAUSES.split(value.casefold()):
            if NEGATED.search(clause) or ROUTINE.search(clause):
                continue
            secrets = SECRET_TERMS.findall(clause)
            if secrets and REQUEST.search(clause):
                positive.setdefault("secrets", (name, "A request and wording about sign-in details occur together"))
            elif len(set(secrets)) >= 2 or secrets and structural:
                positive.setdefault("secrets", (name, "Multiple authentication terms or a separate structural signal support review"))
            if PAYMENT_TERMS.search(clause) and PAYMENT_CHANGE.search(clause) or PAYMENT_ACCOUNT.search(clause):
                positive.setdefault("payment", (name, "Change wording appears with payment or beneficiary details"))
            if URGENCY.search(clause):
                positive.setdefault("urgency", (name, "Pressure wording can increase the need for a separate check"))
            if PRESSURE.search(clause):
                positive.setdefault("pressure", (name, "The wording describes a deadline or threatened access restriction"))
            if AUTHORITY.search(clause):
                positive.setdefault("impersonation", (name, "A claim of authority occurs with another review signal"))
    strong = structural or any(code in positive for code in ("secrets", "payment", "pressure"))
    titles = {"secrets": "Review the sign-in wording", "payment": "Review possible payment changes",
              "urgency": "Urgent or threatening language", "impersonation": "Claim of authority or confidentiality"}
    return [_indicator(code, title, f"{positive[code][1]} in the {positive[code][0]}. Submitted text was not retained.")
            for code, title in titles.items() if code in positive and (code in ("secrets", "payment") or strong)]


def message_report(data: object, *, legacy_receipt: bool = False) -> dict:
    data = _fields(data, {"sender", "identity", "subject", "message"}, {"trusted_domain", "reference"})
    sender = plain(data["sender"], "sender address", 254)
    identity = plain(data["identity"], "claimed sender", 120)
    subject = plain(data["subject"], "subject", 240)
    message = plain(data["message"], "message", 6000, multiline=True)
    expected = _trusted(data.get("trusted_domain", ""))
    reference = plain(data.get("reference", ""), "reference note", 300)
    indicators = []
    host = None
    if sender.count("@") == 1:
        local, domain = sender.rsplit("@", 1)
        if local and not SEPARATOR.search(local):
            try:
                host = _domain(domain)
            except ValueError:
                pass
    if not host:
        indicators.append(_indicator("sender_unknown", "Sender address is unclear", "The submitted sender did not contain a usable address."))
    elif expected and not _matches(host, expected):
        indicators.append(_indicator("sender_mismatch", "Sender domain differs from the known domain",
                                     "The typed sender address and separately supplied domain do not match."))
    if identity and "." in identity and not any(character.isspace() for character in identity):
        try:
            claimed_host = _domain(identity)
        except ValueError:
            claimed_host = None
        if claimed_host and host and not _matches(host, claimed_host):
            indicators.append(_indicator("identity_mismatch", "Claimed domain and sender address differ",
                                         "The name presented as a domain does not match the sender's domain."))
    if host:
        indicators.extend(item for item in inspect_url(domain, expected)["indicators"]
                          if item["code"] in ("international_name", "long_host", "misleading_label"))

    links = URLS.findall(message)[:8]
    link_checks = [inspect_url(url.rstrip(".,;)"), expected) for url in links]
    summaries = {item["code"]: item for result in link_checks for item in result["indicators"]}
    if legacy_receipt:
        for code, pattern, title in LEGACY_WORDING:
            location = [name for name, value in (("subject", subject), ("message", message)) if re.search(pattern, value, re.IGNORECASE)]
            if location:
                indicators.append(_indicator(code, title, f"Relevant wording appears in the {' and '.join(location)}. Text was not retained."))
    else:
        structural = bool({"sender_mismatch", "identity_mismatch", "misleading_label", "unexpected_host", "embedded_credentials"}
                          .intersection([*(item["code"] for item in indicators), *summaries]))
        indicators.extend(_wording_indicators(subject, message, structural))
    indicators.extend(summaries.values())
    if not subject and not message:
        indicators.append(_indicator("message_missing", "Message content is missing", "There is insufficient text to check for language indicators."))
    result = {"comparison": {"Sender domain": host, "Known domain": expected or None,
                           "Claimed identity": "Provided" if identity else "Missing",
                           "Reference note": "Provided, not independently checked" if reference else "Not supplied",
                           "Links reviewed": len(links)}, "indicators": indicators,
            "limitations": ["Only typed sender details and wording were reviewed. Routing headers, sender authentication and the actual sender were not verified.",
                            "The first eight web links in the message body are reviewed offline. Wording and domain indicators do not establish intent."],
            "actions": ["Pause before replying, entering sign-in details or making a payment.",
                        "Verify the request with the claimed organization using a known independent contact.",
                        "If an account, funds or data may already have been exposed, report what occurred in Recover."]}
    if not legacy_receipt:
        codes = {indicator["code"] for indicator in indicators}
        result["assessment"] = ("review" if codes - {"sender_unknown", "message_missing"} else
                                "insufficient" if codes or not expected else "no_supported_indicators")
    return result


def _invoice(value: object) -> dict:
    data = _fields(value, set(), {"supplier", "reference", "amount", "bank", "account", "instructions"})
    result = {key: plain(data.get(key, ""), key.replace("_", " "), limit, multiline=key == "instructions")
              for key, limit in (("supplier", 90), ("reference", 64), ("amount", 16), ("bank", 70), ("account", 36), ("instructions", 700))}
    if result["reference"] and not REFERENCE.fullmatch(result["reference"]):
        raise ValueError("Use letters, numbers or simple separators for an invoice reference")
    digits = result["account"].replace(" ", "").replace("-", "")
    if result["account"] and not re.fullmatch(r"[0-9]{6,24}", digits):
        raise ValueError("Use 6 to 24 digits for an account number, with optional spaces or hyphens")
    result["account"] = digits
    amount = result["amount"]
    if amount and not AMOUNT.fullmatch(amount):
        raise ValueError("Enter a nonnegative MYR amount using digits and up to two decimal places")
    if amount:
        ringgit, _, sen = amount.partition(".")
        result["amount"] = int(ringgit) * 100 + int(sen.ljust(2, "0"))
    else:
        result["amount"] = None
    return result


def invoice_report(data: object, prior: list[dict]) -> dict:
    data = _fields(data, {"previous", "incoming", "reference_confirmed"})
    if type(data["reference_confirmed"]) is not bool:
        raise ValueError("Indicate whether the previous reference was independently checked by your business")
    previous, incoming = _invoice(data["previous"]), _invoice(data["incoming"])
    comparison, indicators = [], []
    for key, title in (("supplier", "Supplier"), ("reference", "Invoice reference"), ("amount", "Amount (MYR)"),
                       ("bank", "Bank"), ("account", "Bank account"), ("instructions", "Payment instructions")):
        before, after = previous[key], incoming[key]
        if before in (None, "") or after in (None, ""):
            state = "missing"
        elif before == after or isinstance(before, str) and " ".join(before.casefold().split()) == " ".join(after.casefold().split()):
            state = "matches"
        else:
            state = "changed"
        if state == "changed":
            indicators.append(_indicator(f"invoice_{key}", f"{title} changed", "The two submitted values differ."))
        if key == "account":
            before, after = ["•••• " + item[-4:] if item else None for item in (before, after)]
        if key == "instructions":
            before, after = ["Provided" if item else None for item in (before, after)]
        comparison.append({"field": key, "label": title, "previous": before, "incoming": after, "state": state})
    if any(row["state"] == "missing" for row in comparison):
        indicators.append(_indicator("invoice_missing", "Some invoice information is missing", "The comparison shows which fields were unavailable."))
    invoice_key = (
        [incoming["supplier"].casefold(), incoming["reference"].casefold()]
        if incoming["supplier"] and incoming["reference"] else None
    )
    duplicate = invoice_key is not None and any(item.get("invoice_key") == invoice_key for item in prior)
    if duplicate:
        indicators.append(_indicator("possible_duplicate", "Potential duplicate invoice reference", "An investigation in this business used the same supplier and invoice reference."))
    exposure = incoming["amount"] if duplicate or any(item["code"] in ("invoice_bank", "invoice_account", "invoice_instructions", "invoice_amount")
                                                       for item in indicators) else None
    return {"comparison": comparison, "invoice_key": invoice_key, "reference_attested": data["reference_confirmed"],
            "amount_at_review_sen": exposure, "indicators": indicators,
            "limitations": ["The previous invoice is an input supplied by your business. CyberBridge did not authenticate either invoice.",
                            "Matching fields are not proof of authenticity. Any amount shown is the submitted amount for review, not a confirmed loss."],
            "actions": ["Pause an unverified payment and contact the supplier through a previously trusted number.",
                        "Ask a second authorized employee to check the reference, amount and payment details independently."]}
