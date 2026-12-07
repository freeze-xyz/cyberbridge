"""Synthetic-only pilot configuration, bounded Bedrock client and durable metering."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from hashlib import sha256
import os
from time import monotonic
import re
from typing import Protocol

from ..config import PRIMARY_REGION, ConfigurationError
from ..core.access import BusinessScope
from . import guidance, image_fixture
from .providers import AIProvider, AIProviderError, BedrockAIProvider, Usage

MODEL = "global.anthropic.claude-haiku-4-5-20251001-v1:0"
ROUTING_APPROVAL = "global-synthetic-only"
DEPLOYMENT_LIMIT = 5        # Default attempts when not explicitly configured.
ESTIMATE_LIMIT = 50_000     # Default estimate cap: USD 0.05, in millionths of a dollar.
MAX_DEPLOYMENT_LIMIT = 100  # Hard ceiling for an explicitly approved deployment allowance.
MAX_ESTIMATE_LIMIT = 1_000_000  # Hard ceiling: USD 1.00 estimated, not an AWS billing cap.
TEXT_INPUT_RESERVE = 4096
IMAGE_INPUT_RESERVE = 6144
_MODEL_ID = re.compile(r"global\.[a-z0-9][a-z0-9.:-]{1,160}", re.ASCII)


def scope_tag(scope: BusinessScope) -> str:
    """Short, non-reversible workspace tag stored on ledger records for the per-workspace cap."""
    return sha256(f"workspace\0{scope.business_id}".encode()).hexdigest()[:16]


class PilotLimit(RuntimeError):
    """A request exceeded the shared synthetic pilot allocation."""


class PilotReceipt(RuntimeError):
    """The request already has a durable reservation."""


@dataclass(frozen=True, slots=True)
class PilotSettings:
    model: str = MODEL
    max_output: int = 256
    requests: int = DEPLOYMENT_LIMIT
    budget: int = ESTIMATE_LIMIT
    connect_timeout: int = 3
    read_timeout: int = 9
    input_rate: int = 1
    output_rate: int = 5
    per_workspace: int = 0  # 0 = no per-workspace cap (only the deployment-wide caps apply).

    def __post_init__(self) -> None:
        if not isinstance(self.model, str) or not _MODEL_ID.fullmatch(self.model):
            raise ConfigurationError("The pilot requires a global Bedrock Runtime inference profile ID")
        if type(self.per_workspace) is not int or not 0 <= self.per_workspace <= MAX_DEPLOYMENT_LIMIT:
            raise ConfigurationError("The per-workspace attempt cap must be between 0 and the deployment ceiling")
        bounds = ((self.max_output, 64, 512), (self.requests, 1, MAX_DEPLOYMENT_LIMIT), (self.budget, 1, MAX_ESTIMATE_LIMIT),
                  (self.connect_timeout, 1, 5), (self.read_timeout, 2, 15), (self.input_rate, 1, 100), (self.output_rate, 1, 100))
        if any(type(value) is not int or not low <= value <= high for value, low, high in bounds):
            raise ConfigurationError("Pilot limits must be within the documented bounds")
        if self.model == MODEL and (self.input_rate < 1 or self.output_rate < 5):
            raise ConfigurationError("Do not configure rates below the Haiku pilot reference rates")

    @classmethod
    def approved(cls, environment: Mapping[str, str] | None = None) -> "PilotSettings | None":
        env = os.environ if environment is None else environment
        if env.get("CB_LIVE_AI") != "true":
            return None
        if env.get("CB_AI_ROUTING_APPROVAL") != ROUTING_APPROVAL:
            raise ConfigurationError("Explicit approval of the global synthetic-only routing is required")
        model = env.get("CB_BEDROCK_MODEL_ID", MODEL)
        if env.get("CB_AI_APPROVED_MODEL") != model:
            raise ConfigurationError("The configured Bedrock model must match the explicitly approved model")
        if env.get("CB_BEDROCK_REGION", PRIMARY_REGION) != PRIMARY_REGION:
            raise ConfigurationError("Use Malaysia as the Bedrock Runtime source region")
        if model != MODEL and not all(name in env for name in ("CB_AI_INPUT_RATE", "CB_AI_OUTPUT_RATE")):
            raise ConfigurationError("A different model needs explicit input and output pricing estimates")
        try:
            return cls(model=model, max_output=int(env.get("CB_AI_MAX_OUTPUT", "256")),
                       requests=int(env.get("CB_AI_MAX_REQUESTS", "5")), budget=int(env.get("CB_AI_BUDGET_MICRO_USD", "50000")),
                       connect_timeout=int(env.get("CB_AI_CONNECT_TIMEOUT", "3")), read_timeout=int(env.get("CB_AI_READ_TIMEOUT", "9")),
                       input_rate=int(env.get("CB_AI_INPUT_RATE", "1")), output_rate=int(env.get("CB_AI_OUTPUT_RATE", "5")),
                       per_workspace=int(env.get("CB_AI_MAX_PER_WORKSPACE", "0")))
        except ValueError as error:
            if isinstance(error, ConfigurationError):
                raise
            raise ConfigurationError("Pilot limits and pricing estimates must use integers") from None

    def estimate(self, usage: Usage) -> int:
        return usage.input_tokens * self.input_rate + usage.output_tokens * self.output_rate

    def reserve(self, image: bool) -> int:
        return self.estimate(Usage(IMAGE_INPUT_RESERVE if image else TEXT_INPUT_RESERVE, self.max_output))


class PilotLedger(Protocol):
    def mutate_ai_ledger(self, scope: BusinessScope, change: Callable[[dict], dict]) -> None: ...
    def read_ai_ledger(self, scope: BusinessScope) -> dict: ...


def provider(settings: PilotSettings) -> AIProvider:
    """Construct the SDK client only on an explicitly approved invocation path."""
    try:
        import boto3
        from botocore.config import Config
        from botocore.exceptions import BotoCoreError
    except ImportError:
        raise AIProviderError("Install the optional Bedrock SDK before enabling the pilot.", "sdk_unavailable") from None
    try:
        client = boto3.client("bedrock-runtime", region_name=PRIMARY_REGION, config=Config(
            connect_timeout=settings.connect_timeout, read_timeout=settings.read_timeout,
            retries={"mode": "standard", "total_max_attempts": 1},
        ))
    except (BotoCoreError, ValueError):
        raise AIProviderError("Check the approved AWS profile and temporary session.", "sdk_configuration") from None
    return BedrockAIProvider(client, settings.model)


class Pilot:
    def __init__(self, settings: PilotSettings, ledger: PilotLedger, make_provider: Callable[[], AIProvider],
                 make_converse: Callable[[], object] | None = None) -> None:
        self.settings = settings
        self.ledger = ledger
        self.make_provider = make_provider
        self.make_converse = make_converse

    def summary(self, scope: BusinessScope) -> dict:
        """Deployment-wide allowance. Counters live in the retained data table, so redeployments do not reset them."""
        attempts = self.ledger.read_ai_ledger(scope)
        reserved = sum(max(item["reserved"], item.get("estimated") or 0) for item in attempts.values())
        stopped = any(item["status"] == "token_envelope" for item in attempts.values())
        remaining = 0 if stopped else max(0, self.settings.requests - len(attempts))
        result = {"attempts_used": len(attempts), "attempts_limit": self.settings.requests, "attempts_remaining": remaining,
                  "reserved_micro_usd": reserved, "budget_micro_usd": self.settings.budget, "stopped": stopped}
        if self.settings.per_workspace:
            used = sum(item.get("scope") == scope_tag(scope) for item in attempts.values())
            result |= {"workspace_limit": self.settings.per_workspace,
                       "workspace_remaining": min(remaining, max(0, self.settings.per_workspace - used))}
        return result

    def _reservation(self, key: str, tag: str, feature: str, estimated: int) -> Callable[[dict], dict]:
        """One durable reservation per model call, under the deployment-wide attempt and estimate caps and the
        optional per-workspace cap. Shared by every live path, so no route can bypass the limits."""
        def reserve(attempts):
            if key in attempts:
                raise PilotReceipt("This live request already has a reservation. It was not repeated.")
            if any(item["status"] == "token_envelope" for item in attempts.values()):
                raise PilotLimit("The pilot stopped after a response exceeded its expected token envelope.")
            if (len(attempts) >= self.settings.requests
                    or sum(max(item["reserved"], item.get("estimated") or 0) for item in attempts.values()) + estimated > self.settings.budget):
                raise PilotLimit("The shared synthetic pilot request or estimated budget limit has been reached.")
            if self.settings.per_workspace and sum(item.get("scope") == tag for item in attempts.values()) >= self.settings.per_workspace:
                raise PilotLimit("This workspace has used its live demonstration attempts.")
            return attempts | {key: {"feature": feature, "reserved": estimated, "status": "reserved", "scope": tag}}
        return reserve

    def invoke_converse(self, scope: BusinessScope, request_id: str, feature: str, request) -> tuple[object, dict]:
        """One metered Converse call (conversation path). No retry. Returns (reply, usage summary)."""
        from .converse import CONVERSE_INPUT_RESERVE, MAX_REQUEST_CHARS
        if self.make_converse is None:
            raise AIProviderError("Conversational inference is not configured.", "pilot_disabled")
        if request.max_tokens != self.settings.max_output or request.size() > MAX_REQUEST_CHARS:
            raise ValueError("The conversation request exceeds the pilot envelope")
        key = sha256(f"{scope.business_id}\0{request_id}".encode()).hexdigest()
        estimated = self.settings.estimate(Usage(CONVERSE_INPUT_RESERVE, self.settings.max_output))
        self.ledger.mutate_ai_ledger(scope, self._reservation(key, scope_tag(scope), feature, estimated))
        usage, status, latency = None, "failed", None
        try:
            started = monotonic()
            try:
                reply = self.make_converse().converse(request)
            finally:
                latency = int((monotonic() - started) * 1000)
            usage = reply.usage
            if reply.simulated or usage is None:
                raise AIProviderError("A live, metered Bedrock response was not returned.", "invalid_response")
            if usage.input_tokens > CONVERSE_INPUT_RESERVE or usage.output_tokens > self.settings.max_output:
                raise AIProviderError("The model exceeded the estimated token envelope. The pilot has been stopped.", "token_envelope")
            status = "validated"
            return reply, {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
                           "estimated_micro_usd": self.settings.estimate(usage), "latency_ms": latency}
        except AIProviderError as error:
            usage = error.usage or usage
            status = error.code
            if usage and (usage.input_tokens > CONVERSE_INPUT_RESERVE or usage.output_tokens > self.settings.max_output):
                status = "token_envelope"
            raise
        finally:
            def complete(attempts):
                record = attempts[key] | {"status": status, "estimated": self.settings.estimate(usage) if usage else None,
                                          "input_tokens": usage.input_tokens if usage else None,
                                          "output_tokens": usage.output_tokens if usage else None, "latency_ms": latency}
                return attempts | {key: record}
            self.ledger.mutate_ai_ledger(scope, complete)

    def invoke(self, scope: BusinessScope, request_id: str, feature: str, *, category: str | None = None) -> tuple[object, dict]:
        if feature in guidance.ROUTES and category is None:
            request = guidance.prepare_synthetic(feature, self.settings.max_output)
            validate = lambda advice: guidance.validate_synthetic(feature, advice)
        elif feature == "image" and category in image_fixture.FIXTURES:
            request = image_fixture.prepare(category, self.settings.max_output)
            validate = lambda advice: image_fixture.validate(category, advice)
        else:
            raise ValueError("Choose a built-in Bedrock training exercise")
        return self.invoke_prepared(scope, request_id, feature, request, validate)

    def invoke_prepared(self, scope: BusinessScope, request_id: str, feature: str, request, validate) -> tuple[object, dict]:
        """Shared durable path: one reservation per request ID, cumulative cap and estimate, no retry."""
        key = sha256(f"{scope.business_id}\0{request_id}".encode()).hexdigest()
        estimated = self.settings.reserve(bool(request.image_png))
        if request.max_tokens != self.settings.max_output or len(request.prompt.encode()) + len((request.system or "").encode()) > 4096:
            raise ValueError("The synthetic request exceeds the pilot envelope")
        self.ledger.mutate_ai_ledger(scope, self._reservation(key, scope_tag(scope), feature, estimated))
        usage = None
        status = "failed"
        latency = None
        try:
            started = monotonic()
            try:
                advice = self.make_provider().advise(request)
            finally:
                latency = int((monotonic() - started) * 1000)
            usage = advice.usage
            if advice.simulated or usage is None:
                raise AIProviderError("A live, metered Bedrock response was not returned.", "invalid_response")
            if (usage.input_tokens > (IMAGE_INPUT_RESERVE if request.image_png else TEXT_INPUT_RESERVE)
                    or usage.output_tokens > self.settings.max_output):
                raise AIProviderError("The model exceeded the estimated token envelope. The pilot has been stopped.", "token_envelope")
            try:
                result = validate(advice)
            except ValueError:
                raise AIProviderError("The Bedrock result did not match the supported evidence schema.", "invalid_response") from None
            status = "validated"
            return result, {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
                            "estimated_micro_usd": self.settings.estimate(usage), "latency_ms": latency}
        except AIProviderError as error:
            usage = error.usage or usage
            status = error.code
            if usage and (usage.input_tokens > (IMAGE_INPUT_RESERVE if request.image_png else TEXT_INPUT_RESERVE)
                          or usage.output_tokens > self.settings.max_output):
                status = "token_envelope"
                raise AIProviderError("The model exceeded the estimated token envelope. The pilot has been stopped.",
                                      status) from None
            raise
        finally:
            def complete(attempts):
                record = attempts[key] | {"status": status, "estimated": self.settings.estimate(usage) if usage else None,
                                          "input_tokens": usage.input_tokens if usage else None,
                                          "output_tokens": usage.output_tokens if usage else None, "latency_ms": latency}
                return attempts | {key: record}

            self.ledger.mutate_ai_ledger(scope, complete)
