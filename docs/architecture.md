# Архитектура системы Credit Scoring

## Обзор компонентов

```
CSV (Give Me Some Credit)
        │
        ▼
 PostgreSQL raw ──► cleaned ──► features ──► enriched
                                      │
                                      ▼
                         Offline Feature Store (PG)
                                      │
                                      ├──► Online Feature Store (Redis)
                                      ├──► Training notebooks → model.joblib
                                      └──► Kafka producer
                                               │
                                               ▼
                                         Kafka topic
                                               │
                                               ▼
                                         Consumer group
                                         (commit after PG+Redis write)
                                               │
                                               ▼
                                         FastAPI /v1/score
                                         + /healthcheck /readycheck
```

## Источники данных

- Kaggle Give Me Some Credit (`cs-training.csv`)
- Web scrape ключевой ставки ЦБ РФ → колонка `key_rate` в enriched

## Хранилища

| Слой | СУБД | Назначение |
|---|---|---|
| raw | PostgreSQL | исходные заявки |
| cleaned | PostgreSQL | очищенные значения |
| features | PostgreSQL | ML-признаки |
| enriched | PostgreSQL | признаки + макро |
| feature_store | PostgreSQL | offline entity features |
| online | Redis | низколатентный lookup |

## ML

- Baseline: Logistic Regression
- Кандидаты: Random Forest, HistGradientBoosting (SVM опционально на subsample)
- HPO: RandomizedSearchCV по HistGBM
- Артефакты: `data/processed/model.joblib`, `preprocessor.joblib`, `metrics.json`

## Инфраструктура

Docker Compose (`deployment/docker-compose.yml`): postgres, redis, kafka (KRaft), api, etl/streaming (profile `tools`).
