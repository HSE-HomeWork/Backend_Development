# Backend Avito

## ID - 320671

## Запуск

Нужны uv и Docker Compose с поддержкой `include`.
Из корня проекта поднимаем окружение, создаём топики и применяем миграции.

```bash
bash docker/setup.sh
```

В отдельных терминалах запускаем API, relay и воркер.

```bash
uv run --locked fastapi dev app/main.py --host 0.0.0.0
uv run --locked python -m app.jobs.outbox_relay
KAFKA_CLIENT_ID=worker-1 uv run --locked python -m app.jobs.moderation_worker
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
