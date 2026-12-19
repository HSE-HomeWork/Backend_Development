# Backend Avito

## ID - 320671

## Запуск

Нужны uv и Docker Compose с поддержкой `include`.
Из корня проекта поднимаем PostgreSQL, Redis, Redpanda, Prometheus и Grafana, создаём топики и накатываем миграции.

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

## Кэш и закрытие объявления

Дважды вызовите `GET /simple_predict?item_id=1` для открытого объявления.
Задержка модели задаётся через `MODEL_DELAY_MIN_S` (0,1 с) и `MODEL_DELAY_MAX_S` (6 с).
По умолчанию `MODEL_FAILURE_RATE=0`, но `MODEL_TIMEOUT_S=3` ограничивает ожидание.
Поэтому при промахе возможен 503. Можно отправить задачу через `/async_predict`.
Воркер повторяет временные сбои до трёх попыток. Успешное решение кэшируется.
Для `GET /moderation_result/1` ключ строится по номеру задачи. Воркер удаляет
старый статус при завершении задачи. TTL обоих ключей по умолчанию составляет 300 с.

Посмотреть ключи можно из корня проекта. Подставьте свои `item_id` и `task_id` вместо единиц.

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

## Метрики и отказы

[Prometheus](http://localhost:9090/targets) опрашивает API (:8000), воркер (:8001)
и relay (:8002) каждые 5 секунд. [Grafana](http://localhost:3000/d/moderation/moderation)
подхватывает дашборд при старте. Доступ администратора анонимный, порт открыт только локально.

- `/health/live` всегда отдаёт 200. `/health/ready` отдаёт 503 без PostgreSQL и 200
  со статусом `degraded` без Redis.
- Redis ждём 150 мс. При сбое GET или SET работаем через БД. Проверка —
  `docker compose stop redis`, запрос к `/simple_predict`, `docker compose start redis`.
  Кэш восстанавливается без перезапуска API. Ошибка DEL по-прежнему откатывает `/close`.
- Пул PostgreSQL ждём до 500 мс, затем отдаём 503. API и воркер освобождают
  соединение до вызова модели. По закону Литтла при 100 промахах/с и задержке
  175 мс понадобилось бы в среднем 17,5 соединений при размере пула 10.

## Нагрузочное тестирование

**Один процесс выдержал 900 RPS в двух прогонах по 30 секунд.** На 1000 RPS
один прогон прошёл [SLO](SLO.md), минутный дал 825 RPS и p99 1,91 с.

После `bash docker/setup.sh` перезапустите API в нагрузочном профиле.
Скрипт добавляет 1000 объявлений в тестовую БД и сохраняет ID в `load/items.json`.

```bash
uv run --locked python -m scripts.seed
MODEL_DELAY_MIN_S=0.05 MODEL_DELAY_MAX_S=0.3 MODEL_FAILURE_RATE=0 uv run --locked uvicorn app.main:app --host 0.0.0.0 --no-access-log
```

Во втором терминале запустите k6. Первый прогон — на пустом тестовом Redis
(`FLUSHDB` только в выделенной БД), второй — на тех же ID без очистки.

```bash
docker compose run --rm k6 run -e RATE=300 -e DURATION=30s /scripts/k6.js
```

19.12.2026, Intel Core 7 240H, Uvicorn, Python 3.14.7, пулы по 10 соединений, TTL 300 с.
Docker Engine был недоступен. k6 0.54.0, PostgreSQL 14.25, Redis 6.0.16,
Prometheus 2.54.1 и Grafana 11.1.4 запускались на хосте. В Compose — PostgreSQL 16 и Redis 8.6.

Задержки в мс. Пропуски — итерации, которые k6 не успел начать.

| Кэш | RATE | Секунды | RPS | p50 | p95 | p99 | Ошибки | Hit ratio | Пропуски |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| холодный | 300 | 30 | 300,02 | 1,54 | 201,48 | 282,67 | 0% | 88,30% | 0 |
| тёплый | 300 | 30 | 300,02 | 1,47 | 2,11 | 2,54 | 0% | 100% | 0 |
| тёплый | 700 | 30 | 699,98 | 0,93 | 6,23 | 19,52 | 0% | 100% | 0 |
| тёплый | 900 | 30 | 899,99 | 1,94 | 77,82 | 258,27 | 0% | 100% | 0 |
| тёплый | 950 | 30 | 950,00 | 1,05 | 18,67 | 35,38 | 0% | 100% | 0 |
| тёплый | 1000 | 30 | 999,98 | 1,13 | 23,50 | 57,41 | 0% | 100% | 0 |
| тёплый | 1500 | 30 | 843,13 | 1695,09 | 2270,65 | 2744,06 | 0,079% | 100% | 18526 |
| тёплый | 1000 | 60 | 825,37 | 928,91 | 1684,70 | 1914,98 | 0,165% | 100% | 9713 |

При 300 RPS прогрев снизил p99 с 283 до 2,54 мс. При RATE=1500 процесс занял
около одного ядра, в обработке было до 1491 запроса. Пул Redis исчерпался
(`MaxConnectionsError`), ошибки кэша достигли 165/с. Из 26 474 запросов
22 780 обслужил кэш. Grafana считает `hit / (hit + miss)` только по успешным
чтениям, поэтому показывает 100% даже при ошибках.

![Нагрузка API и ошибки Redis в Grafana](src/moderation_load.png)

### Проверка алерта

На отдельном стенде с пустой историей Prometheus запустите API и k6 в разных терминалах.
TTL в одну секунду нужен, чтобы запросы доходили до модели.

```bash
MODEL_DELAY_MIN_S=0.05 MODEL_DELAY_MAX_S=0.3 MODEL_FAILURE_RATE=0.2 REDIS_TTL_SECONDS=1 uv run --locked uvicorn app.main:app --host 0.0.0.0 --no-access-log
docker compose run --rm k6 run -e RATE=20 -e DURATION=105s /scripts/k6.js
```

421 ответ 5xx из 2101. [SimplePredictErrorBudgetBurn](http://localhost:9090/alerts)
перешёл в `firing`. k6 ожидаемо завершился с ошибкой.

![Алерт в Prometheus](src/simple_predict_alert.png)

## Бонус

К первому воркеру добавляем ещё два в отдельных терминалах.

```bash
WORKER_METRICS_PORT=8011 KAFKA_CLIENT_ID=worker-2 uv run --locked python -m app.jobs.moderation_worker
WORKER_METRICS_PORT=8012 KAFKA_CLIENT_ID=worker-3 uv run --locked python -m app.jobs.moderation_worker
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
