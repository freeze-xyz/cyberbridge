"""Read provider selection from environment variables without loading secret files."""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

PRIMARY_REGION = "ap-southeast-5"
REGION = re.compile(r"[a-z]{2}(?:-[a-z0-9]+)+-[0-9]+", re.ASCII)
MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9:._/-]{0,2047}", re.ASCII)


class ConfigurationError(ValueError):
    pass


class ProviderName(StrEnum):
    MOCK = "mock"
    BEDROCK = "bedrock"


@dataclass(frozen=True, slots=True)
class Settings:
    ai_provider: ProviderName = ProviderName.MOCK
    bedrock_region: str = PRIMARY_REGION
    bedrock_model_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.ai_provider, ProviderName):
            raise ConfigurationError("CB_AI_PROVIDER must be mock or bedrock")
        if not isinstance(self.bedrock_region, str) or not REGION.fullmatch(self.bedrock_region):
            raise ConfigurationError("CB_BEDROCK_REGION must be an AWS Region name")
        if self.bedrock_model_id is None:
            if self.ai_provider is ProviderName.BEDROCK:
                raise ConfigurationError("CB_BEDROCK_MODEL_ID is required for Bedrock")
        elif not isinstance(self.bedrock_model_id, str) or not MODEL_ID.fullmatch(self.bedrock_model_id):
            raise ConfigurationError("CB_BEDROCK_MODEL_ID must be a model or inference-profile identifier")

    @classmethod
    def from_environment(cls, environment: Mapping[str, str] | None = None) -> "Settings":
        values = os.environ if environment is None else environment
        try:
            provider = ProviderName(values.get("CB_AI_PROVIDER", ProviderName.MOCK))
        except ValueError:
            raise ConfigurationError("CB_AI_PROVIDER must be mock or bedrock") from None
        return cls(
            ai_provider=provider,
            bedrock_region=values.get("CB_BEDROCK_REGION", PRIMARY_REGION),
            bedrock_model_id=values.get("CB_BEDROCK_MODEL_ID") or None,
        )
