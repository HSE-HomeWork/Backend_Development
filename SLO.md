# SLO для GET /simple_predict

За 30 дней при постоянных [300 RPS](METRICS.md#нагрузочное-тестирование) получится 777 600 000 запросов.

## Доступность ≥ 99,5%

При 300 RPS ошибок не было. На краткие сбои БД закладываем один 5xx на 200 запросов.
Бюджет — **3 888 000 ответов 5xx**.

```promql
1 - (
  (sum(increase(http_requests_total{job="api",path="/simple_predict",status=~"5.."}[30d])) or vector(0))
  / sum(increase(http_requests_total{job="api",path="/simple_predict"}[30d]))
)
```

[SimplePredictErrorBudgetBurn](observability/prometheus/alerts.yml) срабатывает,
если доля 5xx за час и за 5 минут одновременно превышает 7,2% (14,4 × 0,5%) целую минуту.

## 99% ответов за 400 мс или быстрее

Холодный p99 — 283 мс. Порог оставляет 100 мс сверх максимальной задержки модели в тесте.
Бюджет — **7 776 000 запросов дольше 400 мс**.

```promql
sum(increase(http_request_duration_seconds_bucket{job="api",path="/simple_predict",le="0.4"}[30d]))
/
sum(increase(http_request_duration_seconds_count{job="api",path="/simple_predict"}[30d]))
```
