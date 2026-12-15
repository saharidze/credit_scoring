# Credit Scoring (Give Me Some Credit)

Итоговый проект курса «Инженер-архитектор в сфере ИИ», **Вариант В: Банковская сфера**.

Система оценки кредитоспособности: ETL в PostgreSQL (слои raw → cleaned → features → enriched), offline/online Feature Store, Kafka streaming, FastAPI inference, Docker Compose.

## Требования бизнеса

| Метрика | Цель |
|---|---|
| AUC-ROC | ≥ 0.75 |
| Интерпретируемость | feature importance / SHAP |
| Fairness | контроль FPR gap по age |
| Latency | < 200 ms на одного клиента |

## Быстрый старт

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env

# данные + обучение
python -c "from src.data.download import download_dataset, write_sample; download_dataset(); write_sample()"
python -m src.models.train --no-svm

# инфраструктура
cd deployment && docker compose up -d postgres redis kafka
# ETL (нужен доступный Postgres)
cd .. && python -m src.etl_pipeline --limit 10000
python -c "from src.feature_store.online import materialize_from_offline; print(materialize_from_offline(1000))"

# API
uvicorn api.main:app --reload --port 8000
```

### Docker (весь стек)

Нужен запущенный Docker Desktop / daemon.

```bash
cd deployment
docker compose up -d --build postgres redis kafka api
docker compose --profile tools run --rm etl
docker compose --profile tools run --rm streaming-producer
docker compose --profile tools run --rm streaming-consumer
```

## Структура (по ТЗ)

```
data/ sql/ notebooks/ src/ api/ streaming/ tests/ deployment/ docs/
```

## API

- Swagger UI: `http://localhost:8000/docs` (OpenAPI: `/openapi.json`)
- `GET /healthcheck`
- `GET /readycheck`
- `POST /v1/score` — тело: признаки клиента, ответ: `default_probability`, `decision`, `latency_ms`

В Swagger есть примеры тел запроса (approve / risky / с `entity_id`).

Пример:

```bash
curl -s http://localhost:8000/v1/score -H 'Content-Type: application/json' -d '{
  "revolving_util": 0.15, "age": 42, "past_due_30_59": 0, "debt_ratio": 0.25,
  "monthly_income": 8000, "num_open_loans": 5, "times_90_late": 0,
  "real_estate_loans": 1, "past_due_60_89": 0, "num_dependents": 1
}'
```

## Тесты

```bash
pytest
```

## Документы

- [docs/requirements.md](docs/requirements.md) — требования и гипотезы
- [docs/architecture.md](docs/architecture.md) — архитектура
- [docs/report.md](docs/report.md) / [docs/report.pdf](docs/report.pdf)
- [docs/presentation.pptx](docs/presentation.pptx) — канон для защиты (13 слайдов); сборка: `python scripts/build_presentation_pptx.py`

## Лицензия данных

Датасет Give Me Some Credit (Kaggle). Проект учебный на публичном стеке (PyPI + Docker Hub).

**Безопасность локального стенда:** дефолтные креды `credit/credit`, Redis без пароля, порты на localhost — только для демо. `model.joblib` — доверенный pickle-артефакт проекта, чужие файлы не загружать.
