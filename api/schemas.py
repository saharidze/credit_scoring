"""Модуль Pydantic-схем API скоринга."""

from pydantic import BaseModel, Field


class ScoreRequest(BaseModel):
    """Запрос на оценку кредитоспособности."""

    revolving_util: float = Field(..., ge=0, le=20)
    age: int = Field(..., ge=18, le=120)
    past_due_30_59: int = Field(..., ge=0, le=50)
    debt_ratio: float = Field(..., ge=0, le=50)
    monthly_income: float = Field(..., ge=0)
    num_open_loans: int = Field(..., ge=0, le=100)
    times_90_late: int = Field(..., ge=0, le=50)
    real_estate_loans: int = Field(..., ge=0, le=50)
    past_due_60_89: int = Field(..., ge=0, le=50)
    num_dependents: int = Field(..., ge=0, le=50)
    income_per_dependent: float | None = None
    total_past_due: int | None = None
    high_util_flag: int | None = None
    entity_id: int | None = None


class ScoreResponse(BaseModel):
    """Ответ скоринга."""

    default_probability: float
    decision: str
    threshold: float
    latency_ms: float
    model_name: str


class HealthResponse(BaseModel):
    """Ответ healthcheck."""

    status: str
