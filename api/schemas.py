"""Модуль Pydantic-схем API скоринга."""

from pydantic import BaseModel, ConfigDict, Field

from src.data.clean import MODEL_CLIP_SPECS


class ScoreRequest(BaseModel):
    """Запрос на оценку кредитоспособности."""

    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")

    revolving_util: float = Field(
        ...,
        ge=MODEL_CLIP_SPECS["revolving_util"][0],
        le=MODEL_CLIP_SPECS["revolving_util"][1],
    )
    age: int = Field(
        ...,
        ge=int(MODEL_CLIP_SPECS["age"][0]),
        le=int(MODEL_CLIP_SPECS["age"][1]),
    )
    past_due_30_59: int = Field(
        ...,
        ge=int(MODEL_CLIP_SPECS["past_due_30_59"][0]),
        le=int(MODEL_CLIP_SPECS["past_due_30_59"][1]),
    )
    debt_ratio: float = Field(
        ...,
        ge=MODEL_CLIP_SPECS["debt_ratio"][0],
        le=MODEL_CLIP_SPECS["debt_ratio"][1],
    )
    monthly_income: float = Field(
        ...,
        ge=MODEL_CLIP_SPECS["monthly_income"][0],
        le=MODEL_CLIP_SPECS["monthly_income"][1],
    )
    num_open_loans: int = Field(
        ...,
        ge=int(MODEL_CLIP_SPECS["num_open_loans"][0]),
        le=int(MODEL_CLIP_SPECS["num_open_loans"][1]),
    )
    times_90_late: int = Field(
        ...,
        ge=int(MODEL_CLIP_SPECS["times_90_late"][0]),
        le=int(MODEL_CLIP_SPECS["times_90_late"][1]),
    )
    real_estate_loans: int = Field(
        ...,
        ge=int(MODEL_CLIP_SPECS["real_estate_loans"][0]),
        le=int(MODEL_CLIP_SPECS["real_estate_loans"][1]),
    )
    past_due_60_89: int = Field(
        ...,
        ge=int(MODEL_CLIP_SPECS["past_due_60_89"][0]),
        le=int(MODEL_CLIP_SPECS["past_due_60_89"][1]),
    )
    num_dependents: int = Field(
        ...,
        ge=int(MODEL_CLIP_SPECS["num_dependents"][0]),
        le=int(MODEL_CLIP_SPECS["num_dependents"][1]),
    )
    entity_id: int | None = None


class ScoreResponse(BaseModel):
    """Ответ скоринга."""

    default_probability: float
    decision: str
    threshold: float
    latency_ms: float
    model_name: str
    features_source: str = "request"


class HealthResponse(BaseModel):
    """Ответ healthcheck."""

    status: str
