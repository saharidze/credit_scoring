# Требования: Credit Scoring

## Бизнес-задача

Оценить вероятность серьёзной просрочки (`SeriousDlqin2yrs`) и поддержать решение approve/decline по кредитной заявке.

## ML-метрики

- **AUC-ROC ≥ 0.75** (основной критерий ТЗ)
- Precision / Recall / F1 при пороге 0.5 (и калибруемый порог под риск-аппетит)
- Latency p95 < 200 ms на одного клиента
- Fairness: `max_fpr_gap` по age-бакетам (18–29 / 30–44 / 45–59 / 60+)

## Функциональные требования

1. Загрузка сырых данных и сохранение в PostgreSQL (слой raw).
2. EDA, очистка, feature engineering → cleaned / features / enriched.
3. Обучение baseline и сравнение ≥3 алгоритмов с HPO.
4. REST API скоринга с валидацией входа.
5. Offline Feature Store (PG) + Online (Redis).
6. Потоковая обработка событий через Kafka.

## Нефункциональные требования

- Публичный стек (PyPI + Docker Hub), без внутренних зависимостей.
- Воспроизводимость: `requirements.txt`, артефакты `model.joblib`.
- Наблюдаемость: `/healthcheck`, `/readycheck`, latency в ответе API.
- Покрытие тестами > 60%.

## Гипотезы экспериментов

1. **H1:** признаки utilization + past-due сильнее demographics (age/dependents) по вкладу в AUC.  
   Метод: feature importance / SHAP mean |value|.
2. **H2:** HistGradientBoosting даёт AUC выше Logistic Regression при latency < 200 ms.  
   Метод: holdout AUC + замер `infer_ms_one`.
3. **H3:** после балансировки классов (`class_weight=balanced`) gap FPR по age < 0.15.  
   Метод: fairness_by_age на test set.

Ожидаемо подтверждается H2 (проверяется в `metrics.json`).

## План A/B

- **Control:** Logistic Regression v1 (baseline).
- **Challenger:** лучшая модель из экспериментов (ожидаемо `hist_gbm_tuned`).
- **Источник данных:** holdout 20% + shadow traffic через Kafka topic `credit.events`.
- **Метрики решения:** AUC, approval rate, observed default rate на одобренных, latency.
- **Критерий выката:** challenger AUC ≥ control + 0.02 и latency < 200 ms, без роста FPR gap.
