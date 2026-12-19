# Backend Avito

## ID - 320671

## Запуск

Нужны uv и Docker Compose с поддержкой `include`.
Из корня проекта поднимаем окружение, создаём топики и применяем миграции.

```bash
bash docker/setup.sh
mkdir -p logs
```

В отдельных терминалах запускаем API, relay и воркер.

```bash
uv run --locked uvicorn app.main:app --host 0.0.0.0 --no-access-log 2>>logs/api.log
uv run --locked python -m app.jobs.outbox_relay 2>>logs/relay.log
KAFKA_CLIENT_ID=worker-1 uv run --locked python -m app.jobs.moderation_worker 2>>logs/worker.log
```

Swagger — <http://localhost:8000/docs>, Redpanda Console — <http://localhost:8080>.

## Проверка

```bash
bash docker/demo.sh
```

Скрипт создаёт объявление, вызывает `POST /async_predict` и печатает URL для `GET /moderation_result/{task_id}`.

## ДЗ6. Метрики и нагрузка

- [Grafana](http://localhost:3000/d/moderation/moderation) — нагрузка, задержки и ошибки.
- [Prometheus](http://localhost:9090/targets) — состояние API, воркера и relay.
- [METRICS.md](METRICS.md) — таймауты, запуск k6, результаты и скриншоты.
- [SLO.md](SLO.md) — цели, бюджет ошибок и PromQL.

## Бонус 1. Ограничение модели

`/predict` и `/simple_predict` делят 32 слота. После 50 мс ожидания API возвращает
503 с `Retry-After: 1`. Метрики — `model_in_flight` и `model_rejected_total`.
Попадания в кэш и воркер слоты не занимают.

[Тест k6](load/bulkhead.js) на `/simple_predict` — 1100 RPS, 12 с, 360 клиентов.
Запускал локально на одном ядре для API, с пустым Redis перед каждым прогоном.

| Лимит | p99 HTTP 200 | Ошибки | Пропуски k6 | Восстановление |
|---|---:|---:|---:|---:|
| Нет | 985 мс | 7,53% | 1016 | 304 мс |
| 32 | 373 мс | 66,56% | 0 | 253 мс |

Восстановление — время до трёх последовательных ответов 200 за ≤400 мс каждый.
С лимитом p99 уложился в SLO, но API отклонил две трети запросов. Пропуски k6 в долю ошибок не входят.

После [подготовки данных](METRICS.md#нагрузочное-тестирование) запустите API с лимитом 0, затем 32.

```bash
export MODEL_DELAY_MIN_S=0.05 MODEL_DELAY_MAX_S=0.3 MODEL_FAILURE_RATE=0
export REDIS_TTL_SECONDS=1 MODEL_QUEUE_TIMEOUT_S=0.05
MODEL_MAX_CONCURRENCY=0 uv run --locked uvicorn app.main:app --host 0.0.0.0 --no-access-log
```

Во втором терминале для каждого прогона выполните `docker compose run --rm k6 run /scripts/bulkhead.js`.

## Бонус 2. Сквозной trace_id

Для открытого объявления с `item_id=1` выполните запрос и после обработки проверьте логи.

```bash
curl -i http://localhost:8000/async_predict -H 'X-Request-ID: hw6-demo' \
  -H 'Content-Type: application/json' -d '{"item_id":1}'
grep -hF hw6-demo logs/{api,relay,worker}.log
```

```jsonl
{"trace_id": "hw6-demo", "level": "INFO", "logger": "api", "message": "POST /async_predict 200"}
{"trace_id": "hw6-demo", "level": "INFO", "logger": "outbox_relay", "message": "Опубликована задача 1"}
{"trace_id": "hw6-demo", "level": "INFO", "logger": "moderation_worker", "message": "Обработано сообщение 0"}
```

Без `X-Request-ID` API создаёт ID сам и возвращает его в заголовке ответа.
Relay берёт `trace_id` из outbox и передаёт в заголовке Kafka. В метрики ID не попадает.

## Кэш и закрытие объявления

При повторном запросе `GET /simple_predict?item_id=1` успешное решение берём из Redis.
Для `GET /moderation_result/1` ключ строится по номеру задачи. TTL — 300 с.

```bash
docker compose exec redis redis-cli
```

```redis
GET moderation:item:1
TTL moderation:item:1
GET moderation:task:1
```

`POST /close` с JSON `{"item_id": 1}` закрывает объявление, удаляет результаты из PostgreSQL
и ключи из Redis. Повторное закрытие также возвращает 204. После закрытия
`/simple_predict`, `/async_predict` и запросы прежних результатов возвращают 404.

## Бонус. Три воркера

К первому воркеру добавляем ещё два в отдельных терминалах.

```bash
WORKER_METRICS_PORT=8011 KAFKA_CLIENT_ID=worker-2 uv run --locked python -m app.jobs.moderation_worker
WORKER_METRICS_PORT=8012 KAFKA_CLIENT_ID=worker-3 uv run --locked python -m app.jobs.moderation_worker
```

В [Consumer Groups](http://localhost:8080/groups/moderation-worker) партиции `0`, `1` и `2` достались `worker-1`, `worker-2` и `worker-3`.

![Распределение партиций moderation-worker](src/screenshots_of_redpanda.jpg)

События с одним `item_id` попадают в одну партицию, поэтому воркер читает их в порядке записи в Kafka.

## Аудит и cron

При рестарте API может потерять аудит из `BackgroundTasks`.
Задача и outbox сохраняются одной транзакцией, relay продолжит публикацию после рестарта.
Для [cron](app/jobs/crontab.example) создайте `logs/` и укажите путь к проекту.

## Тесты

```bash
uv run --locked pytest
uv run --locked pytest -m "not integration"
uv run --locked pytest -m integration
```
