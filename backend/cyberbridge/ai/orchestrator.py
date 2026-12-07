"""Secure, Verify and Recover specialist orchestration with a deterministic fallback.

The provider is always injected. This module never constructs an SDK client and no HTTP route calls it, so it
cannot reach Bedrock by itself. Only allowlisted codes and opaque aliases (ev1, ev2, ...) enter a model request.
Record IDs, labels, messages, reports, URLs and names never do. Output must match the specialist schema, cite
only supplied aliases and pass a content safety check. Otherwise the code-owned rule-based result is returned.
Every result requires human review and can never set a verification status.
"""
from dataclasses import dataclass
import re
from ..services import adaptive
from . import specialists
from .providers import AIProvider, AIProviderError, Advice

MODULES = tuple(specialists.INSTRUCTIONS)
MAX_EVIDENCE = 12
SECTOR_CODES = {"Retail": "retail", "Food and beverage": "food", "Professional services": "professional",
                "Manufacturing": "manufacturing", "Healthcare and wellness": "health"}
SOURCE_PROVENANCE = {"self_reported_gap": "self_reported", "observed_review_indicator": "observed",
                     "user_reported_incident": "user_reported"}
# Output must stay advisory: no links, contact details, markup, code or verification claims.
UNSAFE_OUTPUT = re.compile(r"https?://|www\.|@|<|>|`|\b(?:verified|confirmed|guarantee[sd]?|proven|certainly)\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class ContextPack:
    module: str
    signals: dict[str, str]        # alias -> allowlisted signal code
    sources: dict[str, dict]       # alias -> {"record_id", "provenance", "kind", "topic"}
    business: dict[str, object]    # allowlisted codes only


@dataclass(frozen=True, slots=True)
class CostPolicy:
    """Micro-USD per million tokens, rounded up. Bounds mirror the synthetic pilot."""
    input_rate: int = 1
    output_rate: int = 5
    max_request_micro_usd: int = 10_000

    def estimate(self, input_tokens: int, output_tokens: int) -> int:
        return input_tokens * self.input_rate + output_tokens * self.output_rate


def business_context(workspace, module: str) -> ContextPack:
    """Collect scoped, coded signals for one specialist. The caller has already authorized the workspace."""
    if module not in MODULES:
        raise ValueError("Choose a supported specialist")
    found: list[tuple[str, str, str, str]] = []  # (record_id, signal, kind, topic)
    if module == "secure":
        for issue in workspace.secure.get("issues", {}).values():
            if issue.get("status") in ("open", "in_progress", "reopened", "reassessment_required") and issue.get("key") in adaptive.BY_KEY:
                found.append((issue["finding_id"], "self_reported_gap", "secure_issue", issue["key"]))
    elif module == "verify":
        for item in workspace.investigations.values():
            if item.get("state") == "active" and item.get("report", {}).get("indicators"):
                found.append((item["id"], "observed_review_indicator", "investigation", item["kind"]))
    else:
        for item in workspace.recoveries.values():
            found.append((item["id"], "user_reported_incident", "incident", item["category"]))
    found = found[:MAX_EVIDENCE]
    signals, sources = {}, {}
    for index, (record_id, signal, kind, topic) in enumerate(found, 1):
        alias = f"ev{index}"
        signals[alias] = signal
        sources[alias] = {"record_id": record_id, "provenance": SOURCE_PROVENANCE[signal], "kind": kind, "topic": topic}
    essential = sum(1 for asset in workspace.assets if asset.importance == "essential")
    business = {"sector": SECTOR_CODES.get(workspace.profile.sector, "other"), "essential_assets": min(essential, 10)}
    return ContextPack(module, signals, sources, business)


def _deterministic(pack: ContextPack, reason: str) -> dict:
    """Code-owned guidance built only from allowlisted rule text."""
    sections = {name: [] for name in specialists.SECTIONS}
    for alias, source in pack.sources.items():
        topic, ref = source["topic"], [alias]
        if pack.module == "secure":
            rule = adaptive.BY_KEY[topic]
            sections["evidence_interpretation"].append(f"Your self-assessment reports a gap in {rule.title.lower()}.")
            sections["recommendations"].append(f"Review {rule.title.lower()} with your administrator, then reassess.")
        elif pack.module == "verify":
            sections["evidence_interpretation"].append("Review indicators were observed in the submitted fields.")
            sections["recommendations"].append("Check the request through a contact you already trust before acting.")
        else:
            sections["evidence_interpretation"].append("Your business reported this incident.")
            sections["recommendations"].append("Contain first, preserve evidence, then recover with your trusted provider.")
        for name in ("evidence_interpretation", "recommendations"):
            sections[name][-1] = {"statement": sections[name][-1], "evidence_ids": ref, "uncertainty": "limited"}
    for name in sections:
        sections[name] = sections[name][:4]
    return {"status": "rule_based", "provenance": "rule_based", "reason": reason, "sections": sections}


def _resolve(result: dict, pack: ContextPack) -> dict:
    """Replace aliases with authorized record references and attach their source provenance."""
    sections = {}
    for name, items in result["sections"].items():
        sections[name] = [{"statement": item["statement"], "uncertainty": item["uncertainty"],
                           "evidence": [{"id": pack.sources[alias]["record_id"], "kind": pack.sources[alias]["kind"],
                                         "source_provenance": pack.sources[alias]["provenance"]} for alias in item["evidence_ids"]]}
                          for item in items]
    return result | {"sections": sections, "module": pack.module, "verification_status": None, "requires_review": True}


def _estimate_input(prepared) -> int:
    characters = len(prepared.request.prompt) + len(prepared.request.system or "")
    return characters // 3 + 1  # Conservative: assume a token every three characters.


def run(pack: ContextPack, provider: AIProvider | None, policy: CostPolicy, *, remaining_micro_usd: int) -> dict:
    """One attempt at most. Any refusal, failure or invalid output returns the deterministic result."""
    if not pack.signals:
        return _resolve(_deterministic(pack, "no_evidence"), pack)
    prepared = specialists.prepare(pack.module, pack.signals, context=pack.business)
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
        candidate = specialists.validate_candidate(prepared, response)
        for items in candidate["sections"].values():
            for item in items:
                if UNSAFE_OUTPUT.search(item["statement"]):
                    raise ValueError("Unsafe advisory content")
    except ValueError:
        return _resolve(_deterministic(pack, "invalid_output"), pack) | {"estimated_micro_usd": envelope, "spent_micro_usd": spent}
    return _resolve(candidate, pack) | {"estimated_micro_usd": envelope, "spent_micro_usd": spent,
                                        "model_id": response.model_id}
