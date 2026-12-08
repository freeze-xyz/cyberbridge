"""Bedrock Converse with tool use for the conversational workflow. Requests are built and validated by chat_service.

The provider makes exactly one Converse call per invocation and never retries. Responses are parsed strictly:
only text and toolUse content blocks are accepted, tool inputs must be JSON objects, and anything else is an
unusable response. Every call goes through `Pilot.invoke_converse`, which meters it in the durable ledger.
"""
from collections.abc import Mapping
from dataclasses import dataclass, field
import json
import re

from ..config import PRIMARY_REGION
from .providers import AIProviderError, Usage, _provider_error, _read_usage

CONVERSE_INPUT_RESERVE = 8192   # Input tokens reserved per call (system, tools, history and tool results).
MAX_REQUEST_CHARS = 24_000      # About 8,000 tokens at three characters per token.
TOOL_NAME = re.compile(r"[a-z_]{3,40}", re.ASCII)
TOOL_USE_ID = re.compile(r"[A-Za-z0-9_-]{1,64}", re.ASCII)


@dataclass(frozen=True, slots=True)
class ToolUse:
    tool_use_id: str
    name: str
    input: dict


@dataclass(frozen=True, slots=True)
class ConverseRequest:
    system: str = field(repr=False)
    messages: tuple = field(repr=False)
    tools: tuple = field(repr=False)
    max_tokens: int = 512

    def size(self) -> int:
        return len(self.system) + len(json.dumps([self.messages, self.tools], ensure_ascii=False, default=str))


@dataclass(frozen=True, slots=True)
class ConverseReply:
    text: str = field(repr=False)
    tool_uses: tuple[ToolUse, ...]
    stop_reason: str
    usage: Usage | None = None
    simulated: bool = False


def tool_config(tools) -> dict:
    return {"tools": [{"toolSpec": {"name": item["name"], "description": item["description"],
                                    "inputSchema": {"json": item["schema"]}}} for item in tools]}


class BedrockConverseProvider:
    def __init__(self, client, model_id: str) -> None:
        self._client = client
        self._model_id = model_id

    def converse(self, request: ConverseRequest) -> ConverseReply:
        try:
            # A text-only call (no tools offered) sends no toolConfig, so the model cannot request tools.
            response = self._client.converse(modelId=self._model_id, system=[{"text": request.system}],
                                             messages=list(request.messages), inferenceConfig={"maxTokens": request.max_tokens},
                                             **({"toolConfig": tool_config(request.tools)} if request.tools else {}))
        except Exception as error:
            raise _provider_error(error) from None
        usage = _read_usage(response)
        try:
            return parse(response, usage)
        except (KeyError, TypeError, ValueError):
            raise AIProviderError("Bedrock returned an unusable response", "invalid_response", usage=usage) from None


def parse(response: Mapping, usage: Usage | None) -> ConverseReply:
    stop = response["stopReason"]
    if stop not in ("end_turn", "stop_sequence", "tool_use"):
        raise ValueError("Bedrock did not complete the response")
    message = response["output"]["message"]
    if not isinstance(message, Mapping) or message.get("role") != "assistant" or not isinstance(message.get("content"), list):
        raise ValueError("Bedrock did not return assistant content")
    texts, uses = [], []
    for block in message["content"]:
        if isinstance(block, Mapping) and set(block) == {"text"} and isinstance(block["text"], str):
            texts.append(block["text"])
        elif isinstance(block, Mapping) and set(block) == {"toolUse"} and isinstance(block["toolUse"], Mapping):
            use = block["toolUse"]
            if (not isinstance(use.get("toolUseId"), str) or not TOOL_USE_ID.fullmatch(use["toolUseId"])
                    or not isinstance(use.get("name"), str) or not TOOL_NAME.fullmatch(use["name"])
                    or type(use.get("input")) is not dict):
                raise ValueError("Unsupported tool request")
            uses.append(ToolUse(use["toolUseId"], use["name"], use["input"]))
        else:
            raise ValueError("Unsupported Bedrock content block")
    if stop == "tool_use" and not uses:
        raise ValueError("Tool use without a tool request")
    return ConverseReply("\n".join(texts).strip(), tuple(uses), stop, usage)


def converse_provider(settings) -> BedrockConverseProvider:
    """Construct the SDK client only on an explicitly approved conversational path."""
    try:
        import boto3
        from botocore.config import Config
        from botocore.exceptions import BotoCoreError
    except ImportError:
        raise AIProviderError("Install the optional Bedrock SDK before enabling the pilot.", "sdk_unavailable") from None
    try:
        client = boto3.client("bedrock-runtime", region_name=PRIMARY_REGION, config=Config(
            connect_timeout=settings.connect_timeout, read_timeout=settings.read_timeout,
            retries={"mode": "standard", "total_max_attempts": 1}))
    except (BotoCoreError, ValueError):
        raise AIProviderError("Check the approved AWS profile and temporary session.", "sdk_configuration") from None
    return BedrockConverseProvider(client, settings.model)
