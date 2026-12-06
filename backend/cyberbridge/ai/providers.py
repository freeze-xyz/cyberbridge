"""Advice-only provider interface and offline/mockable implementations."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

from ..config import ConfigurationError, ProviderName, Settings


class AIProviderError(RuntimeError):
    def __init__(self, message: str, code: str = "provider_failed", *, usage: "Usage | None" = None) -> None:
        super().__init__(message)
        self.code = code
        self.usage = usage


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
    image_png: bytes | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not _valid_content(self.prompt, 8_000):
            raise ValueError("Advice prompt must contain 1 to 8000 printable characters")
        if type(self.max_tokens) is not int or not 1 <= self.max_tokens <= 1_024:
            raise ValueError("max_tokens must be an integer between 1 and 1024")
        if self.system is not None and not _valid_content(self.system, 3000):
            raise ValueError("System instructions must contain bounded printable text")
        if self.image_png is not None and (type(self.image_png) is not bytes or len(self.image_png) > 131_072
                                           or not self.image_png.startswith(b"\x89PNG\r\n\x1a\n")):
            raise ValueError("An advice image must be a bounded PNG")


@dataclass(frozen=True, slots=True)
class Usage:
    input_tokens: int
    output_tokens: int

    def __post_init__(self) -> None:
        if any(type(count) is not int or not 0 <= count <= 1_000_000 for count in (self.input_tokens, self.output_tokens)):
            raise ValueError("Invalid provider token usage")


@dataclass(frozen=True, slots=True)
class Advice:
    text: str = field(repr=False)
    model_id: str
    simulated: bool
    usage: Usage | None = None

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
            content = [{"text": request.prompt}]
            if request.image_png:
                content.append({"image": {"format": "png", "source": {"bytes": request.image_png}}})
            response = self._client.converse(
                modelId=self._model_id,
                messages=[{"role": "user", "content": content}],
                inferenceConfig={"maxTokens": request.max_tokens},
                **system,
            )
        except Exception as error:
            raise _provider_error(error) from None

        usage = _read_usage(response)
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
                if not isinstance(block, Mapping) or set(block) != {"text"} or not isinstance(block["text"], str):
                    raise ValueError("Unsupported Bedrock content block")
                blocks.append(block["text"])
            return Advice("\n".join(blocks), self._model_id, simulated=False, usage=usage)
        except (KeyError, TypeError, ValueError):
            raise AIProviderError("Bedrock returned an unusable response", "invalid_response", usage=usage) from None


def _read_usage(response: object) -> Usage | None:
    usage = response.get("usage") if isinstance(response, Mapping) else None
    if isinstance(usage, Mapping):
        inputs, outputs = usage.get("inputTokens"), usage.get("outputTokens")
        if type(inputs) is int and type(outputs) is int and 0 <= inputs <= 1_000_000 and 0 <= outputs <= 1_000_000:
            return Usage(inputs, outputs)
    return None


def _provider_error(error: Exception) -> AIProviderError:
    response = getattr(error, "response", None)
    code = response.get("Error", {}).get("Code") if isinstance(response, dict) else None
    if code in ("ThrottlingException", "ServiceQuotaExceededException", "TooManyRequestsException"):
        return AIProviderError("Bedrock throttled this request. It was not retried.", "throttled")
    if code in ("AccessDeniedException", "UnauthorizedException", "UnrecognizedClientException", "ExpiredTokenException") or type(error).__name__ in (
        "NoCredentialsError", "PartialCredentialsError", "UnauthorizedSSOTokenError", "SSOTokenLoadError", "TokenRetrievalError",
    ):
        return AIProviderError("The AWS identity could not invoke the approved model. Check your SSO session and role permissions.", "access_denied")
    if code in ("ResourceNotFoundException", "ValidationException", "ModelNotReadyException", "ServiceUnavailableException"):
        return AIProviderError("The configured Bedrock model or inference profile is unavailable.", "model_unavailable")
    if code == "ModelTimeoutException" or type(error).__name__ in ("ReadTimeoutError", "ConnectTimeoutError", "EndpointConnectionError"):
        return AIProviderError("Bedrock did not respond within the configured connection or read timeout.", "timeout")
    return AIProviderError("Bedrock request failed")


def select_provider(settings: Settings, *, bedrock_client: ConverseClient | None = None) -> AIProvider:
    if settings.ai_provider is ProviderName.MOCK:
        return MockAIProvider()
    if bedrock_client is None or settings.bedrock_model_id is None:
        raise ConfigurationError("Bedrock requires an explicitly configured runtime client and model")
    return BedrockAIProvider(bedrock_client, settings.bedrock_model_id)
