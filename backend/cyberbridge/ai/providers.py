"""Advice-only provider interface and offline/mockable implementations."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

from ..config import ConfigurationError, ProviderName, Settings


class AIProviderError(RuntimeError):
    pass


def _valid_content(value: object, maximum: int) -> bool:
    return (
        isinstance(value, str)
        and len(value) <= maximum
        and bool(value.strip())
        and all(character.isprintable() or character in "\n\t" for character in value)
    )


@dataclass(frozen=True, slots=True)
class AdviceRequest:
    prompt: str = field(repr=False)
    max_tokens: int = 512
    system: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not _valid_content(self.prompt, 8_000):
            raise ValueError("Advice prompt must contain 1 to 8000 printable characters")
        if type(self.max_tokens) is not int or not 1 <= self.max_tokens <= 1_024:
            raise ValueError("max_tokens must be an integer between 1 and 1024")
        if self.system is not None and not _valid_content(self.system, 3000):
            raise ValueError("System instructions must contain bounded printable text")


@dataclass(frozen=True, slots=True)
class Advice:
    text: str = field(repr=False)
    model_id: str
    simulated: bool

    def __post_init__(self) -> None:
        if not _valid_content(self.text, 12_000):
            raise ValueError("Advice output must contain 1 to 12000 printable characters")


class AIProvider(Protocol):
    def advise(self, request: AdviceRequest) -> Advice: ...


class MockAIProvider:
    def advise(self, request: AdviceRequest) -> Advice:
        return Advice("Simulated response. No security assessment was performed.", "local-mock", simulated=True)


class ConverseClient(Protocol):
    def converse(
        self,
        *,
        modelId: str,
        messages: list[dict[str, object]],
        inferenceConfig: dict[str, int],
        system: list[dict[str, str]] = ...,
    ) -> Mapping[str, object]: ...


class BedrockAIProvider:
    """Translate to Bedrock Runtime Converse using a caller-supplied regional client."""

    def __init__(self, client: ConverseClient, model_id: str) -> None:
        self._client = client
        self._model_id = model_id

    def advise(self, request: AdviceRequest) -> Advice:
        try:
            system = {"system": [{"text": request.system}]} if request.system else {}
            response = self._client.converse(
                modelId=self._model_id,
                messages=[{"role": "user", "content": [{"text": request.prompt}]}],
                inferenceConfig={"maxTokens": request.max_tokens},
                **system,
            )
        except Exception:
            raise AIProviderError("Bedrock request failed") from None

        try:
            if response["stopReason"] not in ("end_turn", "stop_sequence"):
                raise ValueError("Bedrock did not complete the response")
            output = response["output"]
            if not isinstance(output, Mapping) or not isinstance(output.get("message"), Mapping):
                raise ValueError("Bedrock did not return a message")
            message = output["message"]
            content = message.get("content")
            if message.get("role") != "assistant" or not isinstance(content, list):
                raise ValueError("Bedrock did not return assistant content")
            blocks = []
            for block in content:
                if isinstance(block, Mapping) and isinstance(block.get("text"), str):
                    blocks.append(block["text"])
            return Advice("\n".join(blocks), self._model_id, simulated=False)
        except (KeyError, TypeError, ValueError):
            raise AIProviderError("Bedrock returned an unusable response") from None


def select_provider(settings: Settings, *, bedrock_client: ConverseClient | None = None) -> AIProvider:
    if settings.ai_provider is ProviderName.MOCK:
        return MockAIProvider()
    if bedrock_client is None or settings.bedrock_model_id is None:
        raise ConfigurationError("Bedrock requires an explicitly configured runtime client and model")
    return BedrockAIProvider(bedrock_client, settings.bedrock_model_id)
