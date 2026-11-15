"""Config, LLM client & common utilities. Every LLM call in ChennAI goes through here."""

from .calendar import (
    ANCHOR_AS_OF_DATE,
    MONTH_END_SNAPSHOTS,
    SNAPSHOT_DATES,
    snapshot_dates_sentence,
)
from .config import Config, ModelsFile, allowed_models, load_config, load_models_file
from .correlation import CORRELATION_HEADER, new_correlation_id
from .errors import (
    AmbiguousEntityError,
    ChennAIError,
    InternalError,
    MalformedUpstreamError,
    NoDataLoadedError,
    NotFoundError,
    ScopeError,
    StaleDataError,
    UpstreamUnavailableError,
    ValidationError,
)
from .formatting import format_pct, format_usd_billions
from .llm import (
    get_async_llm_client,
    get_evaluator_client,
    get_llm_client,
    model_call_kwargs,
)

__all__ = [
    "ANCHOR_AS_OF_DATE",
    "SNAPSHOT_DATES",
    "MONTH_END_SNAPSHOTS",
    "snapshot_dates_sentence",
    "allowed_models",
    "load_models_file",
    "ModelsFile",
    "Config",
    "load_config",
    "CORRELATION_HEADER",
    "new_correlation_id",
    "get_llm_client",
    "model_call_kwargs",
    "get_async_llm_client",
    "get_evaluator_client",
    "format_pct",
    "format_usd_billions",
    "ChennAIError",
    "NotFoundError",
    "ValidationError",
    "UpstreamUnavailableError",
    "MalformedUpstreamError",
    "NoDataLoadedError",
    "StaleDataError",
    "AmbiguousEntityError",
    "ScopeError",
    "InternalError",
]
