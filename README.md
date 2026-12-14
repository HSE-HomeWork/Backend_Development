# Backend Avito

## ID - 320671

## Запуск

Из корня проекта поднимаем PostgreSQL, Redis и Redpanda, создаём топики и накатываем миграции.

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

## Кэш и закрытие объявления

Дважды вызовите `GET /simple_predict?item_id=1` для открытого объявления.
При промахе модель работает от 100 мс до 6 с. Повторный запрос читает решение из Redis.
Для `GET /moderation_result/1` ключ строится по номеру задачи. Воркер удаляет
старый статус при завершении задачи. TTL обоих ключей по умолчанию составляет 300 с.

Посмотреть ключи можно из корня проекта. Подставьте свои `item_id` и `task_id` вместо единиц.

```bash
docker compose --project-directory . -f docker/compose.yaml exec redis redis-cli
```

```redis
GET moderation:item:1
TTL moderation:item:1
GET moderation:task:1
```

`POST /close` с JSON `{"item_id": 1}` закрывает объявление, удаляет результаты из PostgreSQL
и ключи из Redis. Повторное закрытие также возвращает 204. После закрытия
`/simple_predict`, `/async_predict` и запросы прежних результатов возвращают 404.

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
uv run --locked pytest -m "not integration"
uv run --locked pytest -m integration
```
