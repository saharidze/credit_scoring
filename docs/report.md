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

Алгоритмы: Logistic Regression (baseline), Random Forest, HistGradientBoosting (+ RandomizedSearchCV). SVM доступен в коде на subsample (`--limit ≤5000`), в финальный отчёт не включён.

A/B план: control = logreg, challenger = лучший GBM; метрики AUC, approval rate, default rate, latency.

## 6. Результаты

По holdout 20% (см. `data/processed/metrics.json`):

| Модель | AUC-ROC | Infer ms (1 row) |
|---|---:|---:|
| logreg | 0.8549 | 1.67 |
| random_forest | 0.8609 | 103.85 |
| hist_gbm | 0.8692 | 25.52 |
| hist_gbm_tuned | 0.8696 | 16.07 |

Финальная модель: **hist_gbm_tuned**, AUC ≈ **0.8696** (≥ 0.75). H2 подтверждена. H3 до post-processing не выполнялась (FPR gap по age ≈ 0.34 при пороге 0.5). После калибровки порогов по age-бакетам (`src/models/decision.py`, калибровка на train под глобальный FPR@0.5, оценка на holdout) FPR gap = **0.009** < 0.15 — H3 подтверждена.

| Age | Порог | FPR до | FPR после |
|---|---:|---:|---:|
| 18-29 | 0.638 | 0.408 | 0.209 |
| 30-44 | 0.596 | 0.310 | 0.206 |
| 45-59 | 0.512 | 0.213 | 0.213 |
| 60+ | 0.286 | 0.067 | 0.204 |

Цена: recall 0.789 → 0.761, precision 0.216 → 0.208, AUC не меняется (ранжирование то же).

Shadow A/B на holdout (30 000): control LogReg AUC 0.8549, challenger hist_gbm_tuned AUC 0.8696, gain +0.0147 (< критерия выката +0.02), согласие решений 87.4%. API при наличии `control_model` в bundle возвращает `shadow_probability` / `shadow_decision` (control при пороге 0.5). Пересчёт без HPO: `python -m src.models.train --postprocess`.

Интерпретируемость (permutation importance на holdout, `metrics.json`):

| Признак | mean ΔAUC |
|---|---:|
| total_past_due | 0.098 |
| revolving_util | 0.055 |
| age | 0.011 |
| num_open_loans | 0.009 |
| real_estate_loans | 0.004 |

H1 подтверждена: utilization + past-due сильнее demographics (age/dependents). Артефакты: `model.joblib`, `preprocessor.joblib`.

## 7. Выводы

Достигнуто: полный пайплайн данных и ML, AUC выше порога, API e2e latency в ответе < 200 ms, Docker-стек, feature store и Kafka, тесты и документация.

Ограничения: fairness закрыт только пост-обработкой (разные пороги по возрасту — это осознанное неравное обращение ради равного FPR, FPR@~0.21 высок; пороги калибровались на train, нужен мониторинг на свежем трафике); `age` входит в признаки модели (осознанный trade-off interpretability vs fairness); порог без cost matrix (FPR-цель = глобальный FPR@0.5, не цена ошибок банка); shadow A/B пока только на holdout, gain +0.0147 < +0.02; scrape ключевой ставки зависит от ЦБ и в FEATURE_COLUMNS модели не входит; лучшая модель выбрана по AUC на том же holdout 20%, разница топ-моделей < 0.001.

Рекомендации: threshold tuning под бизнес-cost matrix, добавление key_rate в FEATURE_COLUMNS с ретрейном, накопление shadow-трафика (dual-score в API) и мониторинг drift через Kafka.
