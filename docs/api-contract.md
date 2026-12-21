# API контракт Mini Content Publishing Queue

Базовий префікс — `/`; усі тіла — JSON; часові мітки — ISO 8601 UTC. Правила даних, PATCH і переходів станів визначено лише у `requirements.md`.

## Спільні моделі

**Article**

```json
{"id":12,"title":"Новини дня","draft":"Коротка чернетка матеріалу.","status":"DRAFT","priority":"high","editor_id":2,"created_at":"2026-11-29T10:15:00Z"}
```

**Comment**

```json
{"id":7,"article_id":12,"author_id":1,"text":"Потрібно додати джерело.","created_at":"2026-11-29T10:20:00Z"}
```

**Помилка**

```json
{"detail":{"field":"title","reason":"length must be from 3 to 120 after trim"}}
```

`field` містить назву поля або `request`. Для `404` detail містить resource та id; для `409` — причину конфлікту.

## Огляд маршрутів

| Метод і шлях | Вхід | Успіх | Помилки |
|---|---|---|---|
| `GET /health` | — | `200 {"status":"ok"}` | — |
| `GET /editors` | — | `200` Editor[] | — |
| `POST /articles` | ArticleCreate | `201` Article | `422` |
| `GET /articles` | optional status, priority | `200` Article[] | `422` |
| `GET /articles/{id}` | positive integer id | `200` Article | `404`, `422` |
| `PATCH /articles/{id}` | ArticlePatch | `200` Article | `404`, `409`, `422` |
| `PATCH /articles/{id}/status` | StatusChange | `200` Article | `404`, `409`, `422` |
| `POST /articles/{id}/comments` | CommentCreate | `201` Comment | `404`, `422` |
| `GET /articles/{id}/comments` | positive integer id | `200` Comment[] | `404`, `422` |
| `POST /articles/{id}/triage` | positive integer id, без тіла | `200` TriageResponse | `404`, `422` |

## GET /health

Параметрів немає. Повертає `200 OK` з `{"status":"ok"}`.

## GET /editors

Параметрів немає. Повертає `200 OK`:

```json
[{"id":1,"name":"Editor A"},{"id":2,"name":"Editor B"}]
```

Створення й зміна редакторів не підтримуються.

## POST /articles

Дозволені лише такі поля тіла:

| Поле | Тип | Обов’язковість | Правило |
|---|---|---:|---|
| `title` | string | так | Після trim: 3–120 символів. |
| `draft` | string | ні | До 5000 символів; default `""`. |
| `priority` | string | ні | `low`, `normal`, `high`; default `normal`. |
| `editor_id` | integer/null | ні | `1`, `2` або `null`; default `null`. |

`id`, `created_at` і `status` у тілі заборонені. Успіх — `201 Created` з Article, де сервер установлює id, created_at і `status: "DRAFT"`. `422` повертається для невідомого поля, невалідного типу чи значення.

```http
POST /articles
Content-Type: application/json

{"title":"Новини дня","draft":"Коротка чернетка","priority":"high"}
```

Приклад помилки `422 Unprocessable Content`:

```http
POST /articles
Content-Type: application/json

{"title":"  ні  "}
```

```json
{"detail":{"field":"title","reason":"length must be from 3 to 120 after trim"}}
```

## GET /articles

Повертає Article у порядку створення за зростанням id.

| Query-параметр | Тип | Правило |
|---|---|---|
| `status` | string | `DRAFT`, `IN_REVIEW` або `PUBLISHED`. |
| `priority` | string | `low`, `normal` або `high`. |

Якщо передані обидва параметри, працює логічне AND. Відсутність збігів повертає `200 []`. Невалідний query-параметр повертає `422`.

## GET /articles/{id}

`id` — додатне ціле. Успіх — `200 OK` з Article. Якщо Article відсутній — `404`; якщо id некоректний — `422`.

## PATCH /articles/{id}

Частково змінює тільки Article, який не має статусу `PUBLISHED`. Тіло — непорожній об’єкт, що містить один або кілька полів:

| Поле | Тип | Правило |
|---|---|---|
| `title` | string | Після trim: 3–120 символів. |
| `draft` | string | До 5000 символів; `""` допустимий. |
| `priority` | string | `low`, `normal`, `high`. |
| `editor_id` | integer/null | `1`, `2` або `null`, який знімає призначення. |

Відсутнє поле не змінює значення. `null` у будь-якому полі, крім `editor_id`, невалідний. Валідується все тіло до запису: невалідність одного поля скасовує весь PATCH.

Успіх — `200 OK` з оновленим Article. `404` — Article відсутній; `409` — Article published; `422` — невалідний id, порожнє тіло, невідоме поле або значення.

## PATCH /articles/{id}/status

Тіло містить рівно одне поле:

| Поле | Тип | Правило |
|---|---|---|
| `status` | string | `DRAFT`, `IN_REVIEW`, `PUBLISHED`. |

Успіх — `200 OK` з Article. Дозволені переходи й no-op беруться з матриці `requirements.md`. `404` — Article відсутній; `409` — перехід заборонений; `422` — невалідний id, тіло чи status.

```http
PATCH /articles/12/status
Content-Type: application/json

{"status":"IN_REVIEW"}
```

Якщо Article 12 уже `PUBLISHED`, запит `{"status":"DRAFT"}` повертає `409 Conflict`:

```json
{"detail":{"field":"status","reason":"transition from PUBLISHED to DRAFT is not allowed"}}
```

## POST /articles/{id}/comments

Коментар можна додати до будь-якого наявного Article, зокрема published.

| Поле | Тип | Правило |
|---|---|---|
| `author_id` | integer | Тільки `1` або `2`. |
| `text` | string | Після trim: 1–1000 символів. |

Успіх — `201 Created` з Comment та серверними id, article_id і created_at. `404` — Article відсутній; `422` — невалідний id, author_id, text або структура тіла.

```http
POST /articles/12/comments
Content-Type: application/json

{"author_id":1,"text":"Потрібно додати джерело для другого абзацу."}
```

Помилка для `author_id: 3`:

```json
{"detail":{"field":"author_id","reason":"must be one of: 1, 2"}}
```

## GET /articles/{id}/comments

`id` — додатне ціле. Успіх — `200 OK` з Comment[] у порядку створення за зростанням id; порожній список допустимий. `404` — Article відсутній; `422` — невалідний id.

## POST /articles/{id}/triage

Формує рекомендацію для наявного Article за його `title` і `draft`. Тіло запиту не передається. Endpoint **не** змінює Article, його `priority`, статус, редактора або коментарі.

```json
{
  "article_id": 12,
  "suggestion": {"category": "backend", "priority": "high", "summary": "API повертає HTTP 500."},
  "source": "rule_based",
  "fallback_used": true,
  "error_code": "disabled",
  "needs_review": true,
  "selected_card_ids": ["C-BACKEND"],
  "retrieved_card_ids": ["C-BACKEND"],
  "provider_calls": 0,
  "latency_ms": 0
}
```

`category` має одне зі значень `frontend`, `backend`, `account`, `other`; triage-пріоритет — `low`, `medium` або `high` і є рекомендацією, а не полем Article. `summary` після trim має 1–160 символів. `source` дорівнює `rule_based` для локальних правил або `mock` для валідної тестової відповіді. `error_code` може бути `disabled`, `timeout`, `unavailable`, `invalid_output` або `null`. Усі відповіді потребують перевірки людиною (`needs_review: true`).

Якщо Article не існує, повертається стандартний `404` і provider не викликається. Некоректний id повертає `422`.
