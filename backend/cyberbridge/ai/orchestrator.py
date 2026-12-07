"""Secure, Verify and Recover specialist orchestration with a deterministic fallback.

Data policy (see AGENTS.md):
- A real workspace is explained only by code-owned rules (`explain`). Its records never reach a model.
- A model can receive only a code-owned synthetic scenario (`SCENARIOS`), through the durable pilot ledger, after
  deployment approval and per-request consent.
- Model requests carry allowlisted codes and opaque aliases (ev1, ev2, ...) only, never record IDs or text.
Output must match the specialist schema, cite supplied aliases only and pass a content safety check. Otherwise the
rule-based result is returned. Results always require human review and can never set a verification status.
Recover emergency instructions are always code-owned and are never replaced by model output.
"""
from dataclasses import dataclass
import re
from ..services import adaptive, knowledge, recover_playbooks as playbooks, web_assessment
from . import intelligence, specialists
from .providers import AIProvider, AIProviderError, Advice

MODULES = tuple(specialists.INSTRUCTIONS)
MAX_EVIDENCE = 12
SECTOR_CODES = {"Retail": "retail", "Food and beverage": "food", "Professional services": "professional",
                "Manufacturing": "manufacturing", "Healthcare and wellness": "health"}
SOURCE_PROVENANCE = {"self_reported_gap": "self_reported", "observed_review_indicator": "observed",
                     "user_reported_incident": "user_reported", "controlled_demo_indicator": "controlled_demo"}
UNSAFE_OUTPUT = re.compile(r"https?://|www\.|@|<|>|`|\b(?:verified|confirmed|guarantee[sd]?|proven|certainly)\b", re.IGNORECASE)
POLICY = "Workspace records are explained by code-owned rules. No workspace data is sent to a model."


@dataclass(frozen=True, slots=True)
class ContextPack:
    module: str
    signals: dict[str, str]        # alias -> allowlisted signal code
    facts: dict[str, list[str]]    # alias -> allowlisted fact codes
    sources: dict[str, dict]       # alias -> {"record_id", "provenance", "kind", "topic"}
    business: dict[str, object]    # allowlisted codes only
    emergency: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CostPolicy:
    """Micro-USD per million tokens, rounded up."""
    input_rate: int = 1
    output_rate: int = 5
    max_request_micro_usd: int = 10_000

    def estimate(self, input_tokens: int, output_tokens: int) -> int:
        return input_tokens * self.input_rate + output_tokens * self.output_rate


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def _codes(values) -> list[str]:
    return [code for code in dict.fromkeys(values) if code in specialists.FACT_CODES][:8]


def _emergency(exposures, symptoms, category) -> tuple[str, ...]:
    related = set(playbooks.categories(category, list(exposures), list(symptoms))) if category != "guided" else set()
    return tuple(rule["text"] for rule in playbooks.IMMEDIATE if set(rule["categories"]) & related
                 or set(rule["exposures"]) & set(exposures) or set(rule["symptoms"]) & set(symptoms))


def _pack(module, found, business, emergency=()) -> ContextPack:
    signals, facts, sources = {}, {}, {}
    for index, (record_id, signal, kind, topic, codes) in enumerate(found[:MAX_EVIDENCE], 1):
        alias = f"ev{index}"
        signals[alias], facts[alias] = signal, _codes(codes)
        sources[alias] = {"record_id": record_id, "provenance": SOURCE_PROVENANCE[signal], "kind": kind, "topic": topic}
    return ContextPack(module, signals, facts, sources, business, tuple(dict.fromkeys(emergency)))


def business_context(workspace, module: str) -> ContextPack:
    """Collect scoped, coded signals for one specialist. The caller has already authorized the workspace."""
    if module not in MODULES:
        raise ValueError("Choose a supported specialist")
    found, emergency = [], []
    if module == "secure":
        for issue in workspace.secure.get("issues", {}).values():
            if issue.get("status") in ("open", "in_progress", "reopened", "reassessment_required") and issue.get("key") in adaptive.BY_KEY:
                found.append((issue["finding_id"], "self_reported_gap", "secure_issue", issue["key"], [issue["key"], issue.get("priority", "")]))
        runs = workspace.secure.get("website_checks", [])
        if runs:
            assessment = web_assessment.assess_workspace(runs, {}, None)
            signal = ("observed_review_indicator" if web_assessment.may_prioritize(assessment) else "controlled_demo_indicator")
            outcome = assessment["comparison"] or {}
            for item in assessment["findings"][:4]:
                state = "persisting" if item["check"] in outcome.get("persisting", []) else "new" if outcome else ""
                found.append((assessment["run_id"], signal, web_assessment.target_kind(assessment), slug(item["check"]),
                              [slug(item["check"]), item["severity"], state]))
    elif module == "verify":
        for item in workspace.investigations.values():
            indicators = item.get("report", {}).get("indicators", [])
            if item.get("state") == "active" and indicators:
                found.append((item["id"], "observed_review_indicator", "investigation", item["kind"], [row["code"] for row in indicators]))
    else:
        for item in workspace.recoveries.values():
            found.append((item["id"], "user_reported_incident", "incident", item["category"],
                          [item["category"], *item["exposures"], *item["symptoms"], *item["resources"]]))
            emergency.extend(_emergency(item["exposures"], item["symptoms"], item.get("selected_category", item["category"])))
    essential = sum(1 for asset in workspace.assets if asset.importance == "essential")
    business = {"sector": SECTOR_CODES.get(workspace.profile.sector, "other"), "essential_assets": min(essential, 10)}
    return _pack(module, found, business, emergency)


# ---------------------------------------------------------------- Code-owned synthetic scenarios (the only model inputs)
SCENARIOS = {
    "account_exposure": {"label": "Fictional account exposure: Secure gap, Verify phishing signs and a Recover incident",
                         "module": "recover", "business": {"sector": "professional", "essential_assets": 1},
                         "steps": ["Secure: the self-assessment reports no second sign-in step on staff email.",
                                   "Verify: a message review observed a sender mismatch, urgency and a request for passwords.",
                                   "Recover: the business reported an unexpected sign-in after sharing credentials."],
                         "evidence": [("self_reported_gap", "secure_issue", "mfa", ["mfa", "high"]),
                                      ("observed_review_indicator", "investigation", "message", ["sender_mismatch", "urgency", "secrets"]),
                                      ("user_reported_incident", "incident", "account", ["account", "credentials", "login", "admin"])],
                         "exposures": ["credentials"], "symptoms": ["login"], "category": "account"},
    "secure": {"label": "Fictional clinic: MFA and backup gaps with practice website findings",
               "business": {"sector": "health", "essential_assets": 2},
               "evidence": [("self_reported_gap", "secure_issue", "mfa", ["mfa", "high"]),
                            ("self_reported_gap", "secure_issue", "backups", ["backups", "medium"]),
                            ("controlled_demo_indicator", "controlled_demonstration", "hsts", ["hsts", "medium", "persisting"]),
                            ("controlled_demo_indicator", "controlled_demonstration", "debug_or_diagnostic_headers",
                             ["debug_or_diagnostic_headers", "medium", "new"])]},
    "verify": {"label": "Fictional supplier message asking for changed bank details",
               "business": {"sector": "retail", "essential_assets": 1},
               "evidence": [("observed_review_indicator", "investigation", "message", ["sender_mismatch", "urgency", "payment"]),
                            ("observed_review_indicator", "investigation", "invoice", ["invoice_bank", "invoice_amount"])]},
    "recover": {"label": "Fictional account takeover after a phishing sign-in",
                "business": {"sector": "professional", "essential_assets": 1},
                "evidence": [("user_reported_incident", "incident", "account", ["account", "credentials", "login", "admin"]),
                             ("self_reported_gap", "secure_issue", "mfa", ["mfa", "high"])],
                "exposures": ["credentials"], "symptoms": ["login"], "category": "account"},
}


def scenario(key: str) -> ContextPack:
    spec = SCENARIOS[key] if key in SCENARIOS else None
    if spec is None:
        raise ValueError("Choose a built-in synthetic scenario")
    module = spec.get("module", key)
    found = [(f"synthetic-{key.replace('_', '-')}-{index}", signal, kind, topic, codes)
             for index, (signal, kind, topic, codes) in enumerate(spec["evidence"], 1)]
    emergency = _emergency(spec["exposures"], spec["symptoms"], spec["category"]) if "category" in spec else ()
    return _pack(module, found, dict(spec["business"]), emergency)


# ---------------------------------------------------------------- Rule-based guidance
def _rule_text(module: str, source: dict, signal: str) -> tuple[str, str]:
    """Code-owned text chosen by the kind of evidence, so mixed scenarios read correctly."""
    topic, kind = source["topic"], source["kind"]
    if kind == "secure_issue":
        module = "secure"
    elif kind == "investigation":
        module = "verify"
    elif kind == "incident":
        module = "recover"
    if signal == "controlled_demo_indicator":
        rule = web_assessment.RULES_BY_SLUG.get(topic)
        return (f"The practice website showed a gap in {topic.replace('_', ' ')}. This was not observed on your website.",
                rule.remediation if rule else "Review the same setting with your website provider.")
    if module == "secure" and topic in adaptive.BY_KEY:
        rule = adaptive.BY_KEY[topic]
        return f"Your self-assessment reports a gap in {rule.title.lower()}.", f"Review {rule.title.lower()} with your administrator, then reassess."
    if module == "secure":
        rule = web_assessment.RULES_BY_SLUG.get(topic)
        return (f"Your website showed a gap in {topic.replace('_', ' ')}.",
                rule.remediation if rule else "Review the setting with your website provider.")
    if module == "verify":
        return "Review indicators were observed in the submitted fields.", "Check the request through a contact you already trust before acting."
    book = playbooks.PLAYBOOKS.get(topic)
    return (f"Your business reported this incident{f' ({book.title.lower()})' if book else ''}.",
            "Contain first, preserve evidence, then recover with your trusted provider.")


def _deterministic(pack: ContextPack, reason: str) -> dict:
    sections = {name: [] for name in specialists.SECTIONS}
    for alias, source in pack.sources.items():
        interpretation, recommendation = _rule_text(pack.module, source, pack.signals[alias])
        sections["evidence_interpretation"].append({"statement": interpretation, "evidence_ids": [alias], "uncertainty": "limited"})
        sections["recommendations"].append({"statement": recommendation, "evidence_ids": [alias], "uncertainty": "limited"})
    for name in sections:
        sections[name] = sections[name][:4]
    return {"status": "rule_based", "provenance": "rule_based", "reason": reason, "sections": sections}


def _resolve(result: dict, pack: ContextPack) -> dict:
    sections = {}
    for name, items in result["sections"].items():
        sections[name] = [{"statement": item["statement"], "uncertainty": item["uncertainty"],
                           "evidence": [{"id": pack.sources[alias]["record_id"], "kind": pack.sources[alias]["kind"],
                                         "topic": pack.sources[alias]["topic"],
                                         "source_provenance": pack.sources[alias]["provenance"]} for alias in item["evidence_ids"]]}
                          for item in items]
    return result | {"sections": sections, "module": pack.module, "verification_status": None, "requires_review": True,
                     "emergency": list(pack.emergency)}


def _prepare(pack: ContextPack, max_tokens: int = 900):
    return specialists.prepare(pack.module, pack.signals, context=pack.business, facts=pack.facts, max_tokens=max_tokens)


def _estimate_input(prepared) -> int:
    return (len(prepared.request.prompt) + len(prepared.request.system or "")) // 3 + 1


def validate(prepared, response: Advice) -> dict:
    candidate = specialists.validate_candidate(prepared, response)
    for items in candidate["sections"].values():
        for item in items:
            if UNSAFE_OUTPUT.search(item["statement"]):
                raise ValueError("Unsafe advisory content")
    return candidate


def explain(pack: ContextPack, workspace=None) -> dict:
    """Rule-based explanation of a real workspace. Never calls a model.
    With the workspace, adds cross-service connections, ranked priorities and knowledge articles (additive fields)."""
    result = _resolve(_deterministic(pack, "workspace_policy" if pack.signals else "no_evidence"), pack) | {"policy": POLICY}
    codes = [code for codes in pack.facts.values() for code in codes]
    result["articles"] = [knowledge.present(article) for article in knowledge.for_codes(codes, limit=3)]
    if workspace is not None:
        result["connections"] = [item for item in intelligence.connections(workspace) if pack.module in item["modules"]]
        result["priorities"] = intelligence.priorities(workspace)
    return result


def run(pack: ContextPack, provider: AIProvider | None, policy: CostPolicy, *, remaining_micro_usd: int) -> dict:
    """One attempt at most with an injected provider. Any refusal, failure or invalid output returns rules."""
    if not pack.signals:
        return _resolve(_deterministic(pack, "no_evidence"), pack)
    prepared = _prepare(pack)
    envelope = policy.estimate(_estimate_input(prepared), prepared.request.max_tokens)
    if provider is None:
        return _resolve(_deterministic(pack, "ai_disabled"), pack) | {"estimated_micro_usd": envelope}
    if envelope > policy.max_request_micro_usd or envelope > remaining_micro_usd:
        return _resolve(_deterministic(pack, "budget"), pack) | {"estimated_micro_usd": envelope}
    try:
        response: Advice = provider.advise(prepared.request)
    except AIProviderError as error:
        return _resolve(_deterministic(pack, f"provider_{error.code}"), pack) | {"estimated_micro_usd": envelope}
    spent = policy.estimate(response.usage.input_tokens, response.usage.output_tokens) if response.usage else envelope
    try:
        if response.usage and spent > envelope:
            raise ValueError("Response exceeded the estimated envelope")
        candidate = validate(prepared, response)
    except ValueError:
        return _resolve(_deterministic(pack, "invalid_output"), pack) | {"estimated_micro_usd": envelope, "spent_micro_usd": spent}
    return _resolve(candidate, pack) | {"estimated_micro_usd": envelope, "spent_micro_usd": spent, "model_id": response.model_id}


def run_pilot(pack: ContextPack, pilot, scope, request_id: str) -> dict:
    """Live synthetic path: the shared durable ledger enforces the attempt cap and cumulative estimate."""
    from .pilot import PilotLimit, PilotReceipt
    prepared = _prepare(pack, max_tokens=pilot.settings.max_output)
    try:
        candidate, usage = pilot.invoke_prepared(scope, request_id, f"specialist-{pack.module}", prepared.request,
                                                 lambda advice: validate(prepared, advice))
    except (PilotLimit, PilotReceipt) as error:
        return _resolve(_deterministic(pack, "pilot_limit" if isinstance(error, PilotLimit) else "duplicate_attempt"), pack)
    except AIProviderError as error:
        return _resolve(_deterministic(pack, f"provider_{error.code}"), pack)
    return _resolve(candidate, pack) | {"usage": usage, "model_id": pilot.settings.model,
                                        "inference_profile": pilot.settings.model, "calling_region": "ap-southeast-5"}


def difference(baseline: dict, ai: dict) -> dict:
    """Measurable additions of model reasoning over rule-based output."""
    def items(result):
        return [item for section in result["sections"].values() for item in section]
    base = {item["statement"] for item in items(baseline)}
    new = [item for item in items(ai) if item["statement"] not in base]
    return {"new_statements": len(new),
            "cross_evidence_statements": sum(1 for item in items(ai) if len(item["evidence"]) > 1),
            "sections_added": sorted(name for name in specialists.SECTIONS if ai["sections"][name] and not baseline["sections"][name])}
