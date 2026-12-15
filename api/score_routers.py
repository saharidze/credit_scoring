"""Модуль роутеров кредитного скоринга"""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, HTTPException

from api import deps
from api.constants import (
    DETAIL_EXPLAIN_FAILED,
    DETAIL_HINTS_FAILED,
    DETAIL_MODEL_UNAVAILABLE,
    DETAIL_SCORING_FAILED,
    EXPLAIN_PATH,
    EXPLAIN_SUMMARY,
    HINTS_PATH,
    HINTS_SUMMARY,
    SCORE_PATH,
    SCORE_SUMMARY,
    TAG_SCORING,
)
from api.schemas import ExplainResponse, HintsResponse, ScoreRequest, ScoreResponse
from src.data.clean import FEATURE_COLUMNS, derive_score_features
from src.feature_store.offline import SNAPSHOT_FEATURES
from src.models.decision import age_bucket, decide
from src.models.hints import build_explanation, build_hints

logger = logging.getLogger(__name__)

score_router = APIRouter(tags=[TAG_SCORING])


@score_router.post(SCORE_PATH, response_model=ScoreResponse, summary=SCORE_SUMMARY)
def score(request: ScoreRequest) -> ScoreResponse:
    """
    Функция скоринга одного клиента

    Args:
        request (ScoreRequest): Признаки заёмщика

    Returns:
        ScoreResponse: Вероятность дефолта и решение
    """
    started = time.perf_counter()
    features = request.model_dump()
    entity_id = features.pop("entity_id", None)
    features_source = "request"
    if entity_id is not None:
        try:
            cached = deps.online_fs.get_features(int(entity_id))
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("online feature store unavailable, using request values")
            cached = None
        if cached:
            for key in SNAPSHOT_FEATURES:
                if key in features and cached.get(key) is not None:
                    features[key] = cached[key]

            features_source = "online"

    features = derive_score_features(features)
    payload = {col: float(features[col]) for col in FEATURE_COLUMNS}
    try:
        bundle = deps.get_bundle()
        proba, _ = deps.predict_proba_one(payload, bundle=bundle)
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail=DETAIL_MODEL_UNAVAILABLE) from None
    except Exception:
        logger.exception("score failed")
        raise HTTPException(status_code=500, detail=DETAIL_SCORING_FAILED) from None

    shadow_probability = None
    if bundle.get("control_model") is not None:
        try:
            shadow_probability, _ = deps.predict_proba_one(
                payload, bundle={**bundle, "model": bundle["control_model"]}
            )
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("shadow score failed")

    latency_ms = (time.perf_counter() - started) * 1000
    decision, threshold = decide(proba, payload["age"], bundle.get("age_thresholds"))
    shadow_decision = None
    if shadow_probability is not None:
        shadow_decision, _ = decide(shadow_probability, payload["age"])

    return ScoreResponse(
        default_probability=proba,
        decision=decision,
        threshold=threshold,
        latency_ms=latency_ms,
        model_name=str(bundle["model_name"]),
        features_source=features_source,
        shadow_probability=shadow_probability,
        shadow_decision=shadow_decision,
        age_group=age_bucket(payload["age"]),
    )


@score_router.post(HINTS_PATH, response_model=HintsResponse, summary=HINTS_SUMMARY)
def hints(request: ScoreRequest) -> HintsResponse:
    """
    Функция подбора изменений заявки, повышающих шанс одобрения

    Args:
        request (ScoreRequest): Признаки заёмщика

    Returns:
        HintsResponse: Исходное решение и подсказки по возрастанию риска
    """
    features = request.model_dump(exclude={"entity_id"})
    try:
        bundle = deps.get_bundle()
        proba, items = build_hints(features, bundle, deps.predict_proba_one)
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail=DETAIL_MODEL_UNAVAILABLE) from None
    except Exception:
        logger.exception("hints failed")
        raise HTTPException(status_code=500, detail=DETAIL_HINTS_FAILED) from None

    decision, threshold = decide(proba, features["age"], bundle.get("age_thresholds"))
    return HintsResponse(default_probability=proba, decision=decision, threshold=threshold, hints=items)


@score_router.post(EXPLAIN_PATH, response_model=ExplainResponse, summary=EXPLAIN_SUMMARY)
def explain(request: ScoreRequest) -> ExplainResponse:
    """
    Функция объяснения оценки заявки: вклад параметров и риск при их изменении

    Args:
        request (ScoreRequest): Признаки заёмщика

    Returns:
        ExplainResponse: Вклады параметров и кривые риска
    """
    features = request.model_dump(exclude={"entity_id"})
    try:
        explanation = build_explanation(features, deps.get_bundle())
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail=DETAIL_MODEL_UNAVAILABLE) from None
    except Exception:
        logger.exception("explain failed")
        raise HTTPException(status_code=500, detail=DETAIL_EXPLAIN_FAILED) from None

    return ExplainResponse(**explanation)
