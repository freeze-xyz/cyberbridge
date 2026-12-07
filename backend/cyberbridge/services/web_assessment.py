"""Evidence-based scoring, OWASP Top 10:2025 classification and remediation for stored website observations.

This module performs no network access. It interprets check results that `website_lab` already recorded for
code-owned controlled targets. Only `attention` observations raise the score. `unknown` lowers coverage and
confidence instead. Self-reported answers are shown beside the observations and never change them.
"""
from dataclasses import dataclass

OWASP_2025 = {
    "A01": "Broken Access Control", "A02": "Security Misconfiguration", "A03": "Software Supply Chain Failures",
    "A04": "Cryptographic Failures", "A05": "Injection", "A06": "Insecure Design", "A07": "Authentication Failures",
    "A08": "Software or Data Integrity Failures", "A09": "Security Logging and Alerting Failures",
    "A10": "Mishandling of Exceptional Conditions",
}
SEVERITY_POINTS = {"high": 10, "medium": 5, "low": 2}
SENSITIVE_SECTORS = ("Healthcare and wellness", "Professional services")
STATEMENT = ("Indicative passive checks of one controlled demonstration response. This is not a penetration test and does not "
             "cover every OWASP Top 10:2025 category or every page of a website.")


@dataclass(frozen=True, slots=True)
class CheckRule:
    severity: str
    owasp: tuple[str, ...]
    remediation: str


RULES = {
    "HTTPS response": CheckRule("high", ("A04",), "Serve every page over HTTPS with a certificate from your hosting provider."),
    "TLS certificate validation": CheckRule("high", ("A04",),
                                            "Install a certificate that matches the site name and chains to a public authority. Most hosts provide one free."),
    "TLS certificate expiry": CheckRule("medium", ("A04",), "Renew the certificate and turn on automatic renewal with your hosting provider."),
    "TLS protocol": CheckRule("medium", ("A04",), "Ask your host to allow only TLS 1.2 and 1.3 with modern authenticated-encryption ciphers."),
    "HTTP to HTTPS": CheckRule("medium", ("A04",), "Redirect every plain HTTP request to the same address over HTTPS with a permanent redirect."),
    "HSTS": CheckRule("medium", ("A04", "A02"),
                      "After HTTPS works on every page, add Strict-Transport-Security with a long max-age. Start short and increase it."),
    "Content Security Policy": CheckRule("medium", ("A02",),
                                         "Add a Content-Security-Policy that limits scripts to your own site. It reduces the impact of injected content."),
    "Frame protection": CheckRule("low", ("A02",), "Add frame-ancestors 'none' (or 'self') to the CSP so other sites cannot frame your pages."),
    "MIME type protection": CheckRule("low", ("A02",), "Send X-Content-Type-Options: nosniff on every response."),
    "Referrer policy": CheckRule("low", ("A02",), "Send Referrer-Policy: strict-origin-when-cross-origin or stricter."),
    "Cookie attributes": CheckRule("medium", ("A07", "A02"),
                                   "Mark sign-in and session cookies Secure, HttpOnly and SameSite=Lax or Strict."),
    "Visible version information": CheckRule("low", ("A02",),
                                             "Hide software version numbers in Server and X-Powered-By headers, and keep that software updated."),
    "Debug or diagnostic headers": CheckRule("medium", ("A02", "A10"),
                                             "Turn off debug mode and diagnostic headers on the live site."),
    "Internal address disclosure": CheckRule("low", ("A02",), "Remove internal host names and private addresses from proxy and server headers."),
    "Cross-origin credential policy": CheckRule("high", ("A01", "A02"),
                                                "Allow only the specific trusted origins that need credentialed access. Never combine a wildcard origin with credentials."),
}


RULES_BY_SLUG = {"_".join("".join(ch if ch.isalnum() else " " for ch in name.lower()).split()): rule for name, rule in RULES.items()}
# Provenance of a stored run. Only an observation of the business's own website may change business priorities.
# No route creates "business_website_observation" yet: that requires verified site ownership and an allowlisted,
# rate-limited probe. Controlled demonstration results stay educational.
SOURCES = {"controlled_demo_observation": "controlled_demonstration", "business_website_observation": "business_website"}


def target_kind(assessment: dict | None) -> str:
    return SOURCES.get((assessment or {}).get("source"), "controlled_demonstration")


def may_prioritize(assessment: dict | None) -> bool:
    return target_kind(assessment) == "business_website"


def _tailor(rule: CheckRule, check: str, context: dict) -> str:
    text = rule.remediation
    if context.get("essential"):
        text += " Your website is marked essential, so schedule this change early."
    if context.get("sector") in SENSITIVE_SECTORS and rule.owasp[0] in ("A04", "A07", "A01"):
        text += " Clients may send sensitive personal details through your site, so treat this as a priority."
    if context.get("platform") and check in ("HTTPS response", "TLS certificate validation", "TLS certificate expiry", "TLS protocol"):
        text += f" Check the security or SSL settings in {context['platform']}."
    return text


def _priority(severity: str, context: dict) -> str:
    if severity == "high" or severity == "medium" and (context.get("essential") or context.get("sector") in SENSITIVE_SECTORS):
        return "high"
    return "medium" if severity == "medium" else "low"


def _band(score: int) -> str:
    return "high" if score >= 50 else "elevated" if score >= 25 else "moderate" if score > 0 else "low"


def evaluate(checks: list[dict], context: dict) -> dict:
    findings, points, assessable, unknown = [], 0, 0, 0
    covered = set()
    for row in checks:
        rule = RULES.get(row.get("check"))
        if rule is None:
            continue
        state = row.get("state")
        if state == "unknown":
            unknown += 1
            continue
        if state == "not_applicable":
            continue
        expired = row["check"] == "TLS certificate expiry" and str(row.get("observation", "")).startswith("Expired")
        severity = "high" if expired else rule.severity
        assessable += SEVERITY_POINTS[severity]
        covered.update(rule.owasp)
        if state != "attention":
            continue
        points += SEVERITY_POINTS[severity]
        findings.append({
            "check": row["check"], "severity": severity, "priority": _priority(severity, context), "provenance": "observed",
            "owasp": [{"id": item, "title": OWASP_2025[item]} for item in rule.owasp],
            "observation": row["observation"], "limitation": row["limitation"],
            "remediation": _tailor(rule, row["check"], context),
        })
    order = {"high": 0, "medium": 1, "low": 2}
    findings.sort(key=lambda item: (order[item["priority"]], order[item["severity"]], item["check"]))
    score = min(100, round(100 * points / assessable)) if assessable else 0
    total = sum(1 for row in checks if row.get("check") in RULES)
    assessed = total - unknown
    return {
        "score": score, "band": _band(score) if assessable else "unknown", "findings": findings,
        "coverage": {"assessed": assessed, "total": total},
        "confidence": "none" if not assessed else "limited" if unknown or assessed < total else "indicative",
        "owasp": {"assessed": sorted(covered), "not_assessed": sorted(set(OWASP_2025) - covered), "titles": OWASP_2025},
        "statement": STATEMENT,
    }


def compare(previous: dict, current: dict) -> dict:
    """Reassessment delta between two evaluations of the same controlled target."""
    before = {item["check"] for item in previous["findings"]}
    after = {item["check"] for item in current["findings"]}
    return {"resolved": sorted(before - after), "persisting": sorted(before & after), "new": sorted(after - before),
            "score_change": current["score"] - previous["score"]}


def assess_workspace(runs: list[dict], context: dict, self_reported: str | None) -> dict | None:
    """Evaluate the latest stored run and measure change against the previous one."""
    if not runs:
        return None
    latest = runs[-1]
    result = evaluate(latest["checks"], context) | {
        "run_id": latest["id"], "profile": latest["profile"], "recorded_at": latest["recorded_at"],
        "source": latest.get("source", "controlled_demo_observation"),
    }
    result["target"] = target_kind(result)
    result["may_prioritize"] = may_prioritize(result)
    result["comparison"] = (compare(evaluate(runs[-2]["checks"], context), result) | {
        "previous_run_id": runs[-2]["id"], "previous_profile": runs[-2]["profile"]} if len(runs) > 1 else None)
    serious = any(item["severity"] in ("high", "medium") for item in result["findings"])
    result["self_reported"] = None if self_reported is None else {
        "topic": "website", "answer": self_reported, "provenance": "self_reported",
        "differs": self_reported == "yes" and serious,
        "note": ("The self-assessment reports website protection in place, but the observed demonstration response shows gaps. "
                 "Observed results and self-reported answers are kept separate.") if self_reported == "yes" and serious else
                "Self-reported answers are shown for context and do not change observed results.",
    }
    return result
