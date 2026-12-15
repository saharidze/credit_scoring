"""Модуль Pydantic-схем API скоринга"""

from pydantic import BaseModel, ConfigDict, Field

from api.constants import (
    SCORE_EXAMPLE_APPROVE,
    SCORE_EXAMPLE_BORDERLINE,
    SCORE_EXAMPLE_RISKY,
    SCORE_EXAMPLE_WITH_ENTITY,
)
from src.data.clean import MODEL_CLIP_SPECS


class ScoreRequest(BaseModel):
    """Схема запроса скоринга"""

    model_config = ConfigDict(
        allow_inf_nan=False,
        extra="forbid",
        json_schema_extra={
            "examples": [
                SCORE_EXAMPLE_APPROVE,
                SCORE_EXAMPLE_RISKY,
                SCORE_EXAMPLE_WITH_ENTITY,
                SCORE_EXAMPLE_BORDERLINE,
            ]
        },
    )

    revolving_util: float = Field(
        ...,
        description="Доля использования необеспеченных кредитных лимитов",
        ge=MODEL_CLIP_SPECS["revolving_util"][0],
        le=MODEL_CLIP_SPECS["revolving_util"][1],
        examples=[0.15],
    )
    age: int = Field(
        ...,
        description="Возраст заёмщика, лет",
        ge=int(MODEL_CLIP_SPECS["age"][0]),
        le=int(MODEL_CLIP_SPECS["age"][1]),
        examples=[42],
    )
    past_due_30_59: int = Field(
        ...,
        description="Число просрочек 30–59 дней",
        ge=int(MODEL_CLIP_SPECS["past_due_30_59"][0]),
        le=int(MODEL_CLIP_SPECS["past_due_30_59"][1]),
        examples=[0],
    )
    debt_ratio: float = Field(
        ...,
        description="Отношение месячных долговых платежей к доходу",
        ge=MODEL_CLIP_SPECS["debt_ratio"][0],
        le=MODEL_CLIP_SPECS["debt_ratio"][1],
        examples=[0.25],
    )
    monthly_income: float = Field(
        ...,
        description="Месячный доход до налогов (валюта в датасете не указана)",
        ge=MODEL_CLIP_SPECS["monthly_income"][0],
        le=MODEL_CLIP_SPECS["monthly_income"][1],
        examples=[8000],
    )
    num_open_loans: int = Field(
        ...,
        description="Число открытых кредитов и кредитных линий",
        ge=int(MODEL_CLIP_SPECS["num_open_loans"][0]),
        le=int(MODEL_CLIP_SPECS["num_open_loans"][1]),
        examples=[5],
    )
    times_90_late: int = Field(
        ...,
        description="Число просрочек 90+ дней",
        ge=int(MODEL_CLIP_SPECS["times_90_late"][0]),
        le=int(MODEL_CLIP_SPECS["times_90_late"][1]),
        examples=[0],
    )
    real_estate_loans: int = Field(
        ...,
        description="Число кредитов под недвижимость (ипотека и т.п.)",
        ge=int(MODEL_CLIP_SPECS["real_estate_loans"][0]),
        le=int(MODEL_CLIP_SPECS["real_estate_loans"][1]),
        examples=[1],
    )
    past_due_60_89: int = Field(
        ...,
        description="Число просрочек 60–89 дней",
        ge=int(MODEL_CLIP_SPECS["past_due_60_89"][0]),
        le=int(MODEL_CLIP_SPECS["past_due_60_89"][1]),
        examples=[0],
    )
    num_dependents: int = Field(
        ...,
        description="Число иждивенцев",
        ge=int(MODEL_CLIP_SPECS["num_dependents"][0]),
        le=int(MODEL_CLIP_SPECS["num_dependents"][1]),
        examples=[1],
    )
    entity_id: int | None = Field(
        default=None,
        description=(
            "Идентификатор сущности в feature store; "
            "если задан — часть признаков подставляется из online-кэша"
        ),
        examples=[1],
    )


class ScoreResponse(BaseModel):
    """Схема ответа скоринга"""

    default_probability: float = Field(
        ...,
        description="Оценка вероятности дефолта моделью (0…1)",
    )
    decision: str = Field(
        ...,
        description="Решение по заявке: approve или decline",
    )
    threshold: float = Field(
        ...,
        description="Порог вероятности, с которым сравнивали для решения",
    )
    latency_ms: float = Field(
        ...,
        description="Время обработки запроса на стороне сервиса, мс",
    )
    model_name: str = Field(
        ...,
        description="Имя применённой модели из бандла",
    )
    features_source: str = Field(
        default="request",
        description="Источник признаков: request или online",
    )
    shadow_probability: float | None = Field(
        default=None,
        description="Вероятность дефолта control-моделью (shadow A/B), если есть в бандле",
    )
    shadow_decision: str | None = Field(
        default=None,
        description="Решение control-модели: approve или decline",
    )
    age_group: str | None = Field(
        default=None,
        description="Возрастная группа, для которой взят порог",
    )


class HealthResponse(BaseModel):
    """Схема ответа проверки доступности"""

    status: str = Field(
        ...,
        description="Статус пробы: ok для healthcheck, ready для readycheck",
    )


class Hint(BaseModel):
    """Схема подсказки по изменению заявки"""

    feature: str | None = Field(
        default=None,
        description="Изменяемый признак; null для всех изменений вместе",
    )
    label: str = Field(
        ...,
        description="Текст подсказки",
    )
    current: float | None = Field(
        default=None,
        description="Текущее значение признака",
    )
    suggested: float | None = Field(
        default=None,
        description="Предлагаемое значение признака",
    )
    default_probability: float = Field(
        ...,
        description="Вероятность дефолта после изменения",
    )
    decision: str = Field(
        ...,
        description="Решение после изменения: approve или decline",
    )


class HintsResponse(BaseModel):
    """Схема ответа с подсказками для одобрения"""

    default_probability: float = Field(
        ...,
        description="Вероятность дефолта по заявке без изменений",
    )
    decision: str = Field(
        ...,
        description="Решение по заявке без изменений: approve или decline",
    )
    threshold: float = Field(
        ...,
        description="Порог вероятности для возрастной группы заёмщика",
    )
    hints: list[Hint] = Field(
        default_factory=list,
        description="Изменения, снижающие вероятность дефолта, по возрастанию риска",
    )


class Contribution(BaseModel):
    """Схема вклада параметра заявки в вероятность дефолта"""

    feature: str = Field(..., description="Имя параметра заявки")
    typical: float = Field(..., description="Значение параметра у типичного заёмщика (медиана данных)")
    delta: float = Field(
        ...,
        description="На сколько вероятность дефолта выше, чем при типичном значении параметра",
    )


class CurvePoint(BaseModel):
    """Схема точки кривой риска при изменении параметра"""

    value: float = Field(..., description="Значение параметра")
    default_probability: float = Field(..., description="Вероятность дефолта при этом значении")


class Curve(BaseModel):
    """Схема кривой риска при изменении одного параметра заявки"""

    feature: str = Field(..., description="Имя параметра заявки")
    current: float = Field(..., description="Значение параметра в заявке")
    points: list[CurvePoint] = Field(
        default_factory=list, description="Точки кривой по возрастанию значения"
    )


class ExplainResponse(BaseModel):
    """Схема ответа с объяснением оценки заявки"""

    default_probability: float = Field(..., description="Вероятность дефолта по заявке")
    contributions: list[Contribution] = Field(
        default_factory=list,
        description="Вклады параметров, отличных от типичных, по убыванию модуля",
    )
    curves: list[Curve] = Field(default_factory=list, description="Кривые риска по изменяемым параметрам")
