# Backend Avito

## ID - 320671

## Запуск

Из корня проекта поднимаем PostgreSQL и Redpanda, создаём топики и накатываем миграции.

```bash
bash docker/setup.sh
```

В отдельных терминалах запускаем API, relay и воркер.

```bash
uv run --locked fastapi dev app/main.py
uv run --locked python -m app.jobs.outbox_relay
KAFKA_CLIENT_ID=worker-1 uv run --locked python -m app.jobs.moderation_worker
```

Swagger — <http://localhost:8000/docs>, Redpanda Console — <http://localhost:8080>.

## Проверка

```bash
bash docker/demo.sh
```

Скрипт создаёт объявление, вызывает `POST /async_predict` и печатает URL для `GET /moderation_result/{task_id}`.

## Бонус

К первому воркеру добавляем ещё два в отдельных терминалах.

```bash
KAFKA_CLIENT_ID=worker-2 uv run --locked python -m app.jobs.moderation_worker
KAFKA_CLIENT_ID=worker-3 uv run --locked python -m app.jobs.moderation_worker
```

В [Consumer Groups](http://localhost:8080/groups/moderation-worker) партиции `0`, `1` и `2` достались `worker-1`, `worker-2` и `worker-3`.

![Распределение партиций moderation-worker](src/screenshots_of_redpanda.jpg)

События с одним `item_id` попадают в одну партицию, поэтому воркер читает их в порядке записи в Kafka.

## Аудит и cron

Ответ на вопрос вот из первой части ДЗ - при перезапуске запись в аудит может потеряться, потому что `BackgroundTasks` живёт в памяти API. Задачу и outbox сохраняем в БД одной транзакцией, поэтому relay подхватит событие после перезапуска.

Для мониторинга и очистки создаём `logs/` и подставляем путь к проекту в [crontab.example](app/jobs/crontab.example).

## Тесты

```bash
uv run --locked pytest
```
