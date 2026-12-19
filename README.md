# Backend Avito · 320671

## Запуск

Из корня проекта, нужны uv и Docker Compose с поддержкой `include`.

```bash
bash docker/setup.sh
# Дальше каждый процесс в отдельном терминале
uv run --locked fastapi dev app/main.py --host 0.0.0.0
uv run --locked python -m app.jobs.outbox_relay
KAFKA_CLIENT_ID=worker-1 uv run --locked python -m app.jobs.moderation_worker
```

[Swagger](http://localhost:8000/docs) · [Redpanda](http://localhost:8080) · [Grafana](http://localhost:3000/d/moderation/moderation) · [Prometheus](http://localhost:9090/targets)

`bash docker/demo.sh` создаёт задачу и печатает URL результата.
`uv run --locked pytest` запускает все тесты, `-m "not integration"` исключает контейнеры.

## Таймауты и кэш

- Модель отвечает за 0,1–6 с. После 3 с API возвращает 503. У воркера до трёх попыток.
- Redis ждём 150 мс. При сбое GET или SET обращаемся к PostgreSQL.
- Соединение с БД ждём до 500 мс. API и воркер освобождают его до вызова модели.
  Иначе по закону Литтла при 100 промахах/с и задержке 175 мс понадобилось бы 17,5 соединений при пуле 10.
- `/health/live` всегда отдаёт 200. `/health/ready` без БД отдаёт 503, без Redis — 200 и `degraded`.

Ключи `moderation:item:1` и `moderation:task:1` живут 300 с.
`POST /close` с телом `{"item_id":1}` удаляет результаты и ключи.
Повторное закрытие возвращает 204, чтение — 404. Ошибка DEL откатывает закрытие.

## Нагрузочное тестирование

**Один процесс выдержал 900 RPS в двух прогонах по 30 с.**
На 1000 RPS минутный прогон нарушил [SLO](SLO.md) по задержке.

Создайте 1000 объявлений в тестовой БД и перезапустите API.

```bash
uv run --locked python -m scripts.seed
MODEL_DELAY_MIN_S=0.05 MODEL_DELAY_MAX_S=0.3 MODEL_FAILURE_RATE=0 uv run --locked uvicorn app.main:app --host 0.0.0.0 --no-access-log
```

Во втором терминале запустите k6 дважды на тех же ID. Первый раз с пустым Redis, второй — без очистки.

```bash
docker compose run --rm k6 run -e RATE=300 -e DURATION=30s /scripts/k6.js
```

19.12.2026 · Core 7 240H · Python 3.14 · пулы по 10 соединений.
Docker был недоступен. Замеры локальные, k6 0.54, PostgreSQL 14 и Redis 6.
Задержки в мс.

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

При RATE=1500 API занял около ядра, пул Redis исчерпался (`MaxConnectionsError`).
В обработке было до 1491 запроса. Hit ratio исключает ошибки чтения, поэтому даже при 165 ошибках/с видны 100%.

![Нагрузка API и ошибки Redis](src/moderation_load.png)

### Проверка алерта

На чистом Prometheus перезапустите API и повторите тест. Короткий TTL увеличит число вызовов модели.

```bash
MODEL_DELAY_MIN_S=0.05 MODEL_DELAY_MAX_S=0.3 MODEL_FAILURE_RATE=0.2 REDIS_TTL_SECONDS=1 uv run --locked uvicorn app.main:app --host 0.0.0.0 --no-access-log
docker compose run --rm k6 run -e RATE=20 -e DURATION=105s /scripts/k6.js
```

421 ответ 5xx из 2101. [SimplePredictErrorBudgetBurn](http://localhost:9090/alerts) перешёл в `firing`.

![Алерт в Prometheus](src/simple_predict_alert.png)

## Kafka и аудит

Для [трёх партиций](src/screenshots_of_redpanda.jpg) запустите ещё два воркера
с разными `KAFKA_CLIENT_ID` и `WORKER_METRICS_PORT` (8011 и 8012).
Kafka сохраняет порядок событий по `item_id`.

При рестарте API может потерять аудит из `BackgroundTasks`.
Задача и outbox сохраняются одной транзакцией, relay продолжит публикацию после рестарта.
Для [cron](app/jobs/crontab.example) создайте `logs/` и укажите путь к проекту.
