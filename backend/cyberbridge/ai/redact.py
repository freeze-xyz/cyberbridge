"""Redaction of conversation text before it is stored or sent to a model.

Links become opaque handles (the URL itself is analysed offline by a tool and never reaches the model). Email
addresses, phone numbers, MyKad-style identity numbers, long digit runs such as account numbers and values typed
after a password or code keyword are replaced with labels. Redaction reduces exposure. It is not a guarantee, which
is why the conversation also requires fictional inputs and explicit consent.
"""
import re

URL = re.compile(r"\b(?:https?://|www\.)[^\s<>\"']+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|my|info|biz|xyz|top|io|co|app|site|online)"
                 r"(?:/[^\s<>\"']*)?", re.IGNORECASE)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SECRET = re.compile(r"\b(password|passcode|pin|otp|code|kata laluan|kod)(\s*(?:is|was|:|=|ialah|adalah)\s*)(\S+)", re.IGNORECASE)
MYKAD = re.compile(r"\b\d{6}-?\d{2}-?\d{4}\b")
PHONE = re.compile(r"(?:\+?60|\b0)1\d[- ]?\d{3,4}[- ]?\d{4}\b|\+?60[- ]?\d{1,2}[- ]?\d{3,4}[- ]?\d{4}\b")
DIGITS = re.compile(r"\b\d(?:[\d -]{4,}\d)\b")


def redact(text: str, first_handle: int = 1) -> tuple[str, list[str], dict[str, int]]:
    """Return (redacted text, extracted links in handle order, counts by kind)."""
    counts: dict[str, int] = {}
    links: list[str] = []

    def count(kind: str) -> None:
        counts[kind] = counts.get(kind, 0) + 1

    def link(match: re.Match) -> str:
        value = match.group(0).rstrip(".,;)")
        links.append(value)
        count("link")
        return f"[link a{first_handle + len(links) - 1}]" + match.group(0)[len(value):]

    text = EMAIL.sub(lambda m: (count("email"), "[email]")[1], text)
    text = URL.sub(link, text)
    text = SECRET.sub(lambda m: (count("secret"), f"{m.group(1)}{m.group(2)}[secret]")[1], text)
    text = MYKAD.sub(lambda m: (count("id_number"), "[id number]")[1], text)
    text = PHONE.sub(lambda m: (count("phone"), "[phone]")[1], text)
    text = DIGITS.sub(lambda m: (count("number"), "[number]")[1] if len(re.sub(r"\D", "", m.group(0))) >= 6 else m.group(0), text)
    return text, links, counts
