"""Модуль констант HTTP API кредитного скоринга"""

from pathlib import Path

API_TITLE = "Credit Scoring API"
API_VERSION = "1.0.0"
API_DESCRIPTION = (
    "Сервис кредитного скоринга: вероятность дефолта и решение approve/decline "
    "по признакам заёмщика. Документация OpenAPI — /docs."
)

HEALTHCHECK_PATH = "/healthcheck"
READYCHECK_PATH = "/readycheck"
SCORE_PATH = "/v1/score"

HEALTHCHECK_SUMMARY = "Проверка живости сервиса"
READYCHECK_SUMMARY = "Проверка готовности PostgreSQL, Redis и модели"
SCORE_SUMMARY = "Скоринг одного заёмщика"

HEALTH_OK_STATUS = "ok"
READY_STATUS = "ready"

TAG_HEALTH = "Health"
TAG_SCORING = "Scoring"

TAGS_METADATA = [
    {"name": TAG_HEALTH, "description": "Пробы живости и готовности"},
    {"name": TAG_SCORING, "description": "Запросы кредитного скоринга"},
]

SCORE_EXAMPLE_APPROVE = {
    "revolving_util": 0.15,
    "age": 42,
    "past_due_30_59": 0,
    "debt_ratio": 0.25,
    "monthly_income": 8000,
    "num_open_loans": 5,
    "times_90_late": 0,
    "real_estate_loans": 1,
    "past_due_60_89": 0,
    "num_dependents": 1,
}
SCORE_EXAMPLE_RISKY = {
    "revolving_util": 0.85,
    "age": 28,
    "past_due_30_59": 2,
    "debt_ratio": 0.9,
    "monthly_income": 2500,
    "num_open_loans": 8,
    "times_90_late": 1,
    "real_estate_loans": 0,
    "past_due_60_89": 1,
    "num_dependents": 3,
}
SCORE_EXAMPLE_WITH_ENTITY = {**SCORE_EXAMPLE_APPROVE, "entity_id": 1}

DETAIL_POSTGRES_UNAVAILABLE = "postgres unavailable"
DETAIL_REDIS_UNAVAILABLE = "redis unavailable"
DETAIL_MODEL_UNAVAILABLE = "model unavailable"
DETAIL_SCORING_FAILED = "scoring failed"

UI_PATH = "/"
UI_PAGE = Path(__file__).with_name("static") / "index.html"

HINTS_PATH = "/v1/hints"
HINTS_SUMMARY = "Подсказки, какие параметры изменить для одобрения"
DETAIL_HINTS_FAILED = "hints failed"
SCORE_EXAMPLE_BORDERLINE = {
    "revolving_util": 0.9,
    "age": 28,
    "past_due_30_59": 0,
    "debt_ratio": 0.5,
    "monthly_income": 2500,
    "num_open_loans": 7,
    "times_90_late": 0,
    "real_estate_loans": 0,
    "past_due_60_89": 0,
    "num_dependents": 2,
}
EXPLAIN_PATH = "/v1/explain"
EXPLAIN_SUMMARY = "Вклад параметров заявки в риск и риск при их изменении"
DETAIL_EXPLAIN_FAILED = "explain failed"
