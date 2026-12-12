"""Модуль FastAPI сервиса кредитного скоринга."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from sqlalchemy import text

from api.schemas import HealthResponse, ScoreRequest, ScoreResponse
from src.data.clean import FEATURE_COLUMNS
from src.feature_store import online as online_fs
from src.models.train import load_model_bundle, predict_proba_one
from src.utils.config import get_settings
from src.utils.db import get_engine

logger = logging.getLogger(__name__)
THRESHOLD = 0.5
_bundle: dict | None = None


def _get_bundle() -> dict:
    global _bundle
    if _bundle is None:
        _bundle = load_model_bundle()
    return _bundle


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Жизненный цикл: прогрев модели при старте."""
    logging.basicConfig(level=get_settings().log_level)
    try:
        _get_bundle()
        logger.info("model loaded")
    except Exception:
        logger.exception("model not loaded at startup")
    yield


app = FastAPI(
    title="Credit Scoring API",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/healthcheck", response_model=HealthResponse)
def healthcheck() -> HealthResponse:
    """Эндпоинт liveness."""
    return HealthResponse(status="ok")


@app.get("/readycheck", response_model=HealthResponse)
def readycheck() -> HealthResponse:
    """Эндпоинт readiness: PG + Redis + model."""
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        logger.exception("postgres not ready")
        raise HTTPException(status_code=503, detail="postgres unavailable") from None

    if not online_fs.ping():
        raise HTTPException(status_code=503, detail="redis unavailable")

    try:
        _get_bundle()
    except Exception:
        logger.exception("model not ready")
        raise HTTPException(status_code=503, detail="model unavailable") from None

    return HealthResponse(status="ready")


@app.post("/v1/score", response_model=ScoreResponse)
def score(request: ScoreRequest) -> ScoreResponse:
    """Эндпоинт скоринга одного клиента."""
    features = request.model_dump()
    entity_id = features.pop("entity_id", None)
    if entity_id is not None:
        cached = online_fs.get_features(int(entity_id))
        if cached:
            for key in (
                "revolving_util",
                "debt_ratio",
                "monthly_income",
                "age",
                "num_open_loans",
                "total_past_due",
                "income_per_dependent",
                "high_util_flag",
            ):
                if key in cached and cached[key] is not None:
                    features[key] = cached[key]

    if features.get("income_per_dependent") is None:
        features["income_per_dependent"] = features["monthly_income"] / max(
            features["num_dependents"], 1
        )
    if features.get("total_past_due") is None:
        features["total_past_due"] = (
            features["past_due_30_59"]
            + features["times_90_late"]
            + features["past_due_60_89"]
        )
    if features.get("high_util_flag") is None:
        features["high_util_flag"] = int(features["revolving_util"] > 0.7)

    payload = {col: float(features[col]) for col in FEATURE_COLUMNS}
    try:
        proba, latency_ms = predict_proba_one(payload)
        model_name = str(_get_bundle()["model_name"])
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="model unavailable") from None
    except Exception:
        logger.exception("score failed")
        raise HTTPException(status_code=500, detail="scoring failed") from None

    decision = "decline" if proba >= THRESHOLD else "approve"
    return ScoreResponse(
        default_probability=proba,
        decision=decision,
        threshold=THRESHOLD,
        latency_ms=latency_ms,
        model_name=model_name,
    )
