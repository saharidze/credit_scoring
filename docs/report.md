# Отчёт: система кредитного скоринга (Вариант В)

## 1. Введение

Банки принимают решение о выдаче кредита в условиях асимметрии информации: важно одновременно не отказать платёжеспособным клиентам и не пропустить высокорисковые заявки. Задача проекта — построить воспроизводимую систему скоринга на датасете **Give Me Some Credit**, покрывающую полный цикл: требования → данные → обучение → feature store → streaming → API → документация.

Цель: AUC-ROC ≥ 0.75, интерпретируемость, контроль fairness по возрасту, инференс < 200 ms.

## 2. Требования

Функциональные: загрузка данных в PostgreSQL, слои raw/cleaned/features/enriched, обучение и сравнение моделей, REST API, offline/online feature store, Kafka producer/consumer.

Нефункциональные: публичный стек без внутренних зависимостей, покрытие тестами > 60%, health/ready probes, воспроизводимые артефакты модели.

ML-метрики: AUC-ROC, precision/recall/F1, latency, max FPR gap по age-бакетам.

Подробности — `docs/requirements.md`.

## 3. Архитектура

Компоненты: CSV → PostgreSQL (4 логических слоя) → Feature Store (PG + Redis) → обучение → `model.joblib` → FastAPI. Параллельно Kafka доставляет feature updates; consumer фиксирует offset только после успешной записи в PG и Redis.

Технологии: Python 3.12/3.11, pandas, scikit-learn, FastAPI, SQLAlchemy, Redis, aiokafka, Docker Compose.

Диаграмма: `docs/architecture.png`.

## 4. Анализ данных

Датасет: 150 000 заявок, целевая `SeriousDlqin2yrs` (~6.7% положительного класса — сильный дисбаланс).

Проблемы: пропуски `MonthlyIncome` и `NumberOfDependents`, экстремальные outliers в utilization/debt_ratio, коррелированные past-due признаки.

Решения: медианная импутация дохода, fill dependents=0, clip выбросов, derived features (`income_per_dependent`, `total_past_due`, `high_util_flag`), `class_weight=balanced` при обучении. Макро-обогащение: ключевая ставка ЦБ (`key_rate`).

## 5. Методология

Гипотезы:

1. utilization + past-due важнее demographics;
2. HistGradientBoosting превосходит logreg по AUC при latency < 200 ms;
3. FPR gap по age < 0.15 после балансировки.

Алгоритмы: Logistic Regression (baseline), Random Forest, HistGradientBoosting (+ RandomizedSearchCV), SVM на subsample 3k.

A/B план: control = logreg, challenger = лучший GBM; метрики AUC, approval rate, default rate, latency.

## 6. Результаты

По holdout 20% (см. `data/processed/metrics.json`):

| Модель | AUC-ROC | Infer ms (1 row) |
|---|---:|---:|
| logreg | 0.8549 | 1.67 |
| random_forest | 0.8609 | 103.85 |
| hist_gbm | 0.8692 | 25.52 |
| hist_gbm_tuned | 0.8696 | 16.07 |
| svm (3k subsample) | 0.8037 | 1.68 |

Финальная модель: **hist_gbm_tuned**, AUC ≈ **0.8696** (≥ 0.75). H2 подтверждена. H3 не подтверждена (FPR gap по age остаётся заметным — ограничение и тема для калибровки порогов / fairness constraints).

Интерпретируемость: feature importance / SHAP summary (`src/models/explain.py`). Артефакты: `model.joblib`, `preprocessor.joblib`.

## 7. Выводы

Достигнуто: полный пайплайн данных и ML, AUC выше порога, API с latency << 200 ms, Docker-стек, feature store и Kafka, тесты и документация.

Ограничения: fairness gap по возрасту; SVM не масштабируется на полный датасет без приближений; scrape ключевой ставки зависит от доступности сайта ЦБ.

Рекомендации: threshold tuning под бизнес-cost matrix, fairness-aware post-processing, мониторинг drift через Kafka shadow traffic.
