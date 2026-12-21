# Рішення щодо AI-тестів і формування набору T1 (ЛР3 — учасник 2, Нікулін Андрій)

- **Базова версія R0:** тег `lab02-implemented` (`e904b85`) / база `main` (`e4f5a25`, ідентичний код у `app/` і `tests/`).
- **Первинна AI-відповідь (до редагування):** [reports/lr3/t-ai-draft.txt](t-ai-draft.txt).
- **Існуючі тести T0:** не змінювалися (`tests/test_articles.py`, `tests/test_baseline.py`, `tests/test_comments.py`, `tests/test_experiment.py`) — набір `T0` (`174` тести) залишено замороженим.
- **Новий файл T1:** `tests/test_lr3_t1.py` (`8` прийнятих AI-тестів + `2` власні сценарії, `13` параметризованих кейсів pytest).

## 1. Зіставлення T0 з AC/вимогами ЛР1 та знайдені прогалини

| Область / AC | Що вже покрито в T0 | Яка прогалина залишалася |
|---|---|---|
| `FR-01`, `FR-07` (`O'Brien` / M3) | Звичайні українські та латинські назви, межі `3`/`120` | Не було тесту точного збереження апострофа `O'Brien` та SQL-спецсимволів у `title`/`draft`. |
| `FR-02`, §5.4 (`MAX_SQLITE_INT`) | Невалідні `id` (`0`, `-1`, `abc`, `1.5`, `2^63`) на `GET /articles/{id}` і коментарях | Не перевірялися валідна межа `2^63 - 1` (`404` на всіх 5 item-маршрутах) та переповнення `2^63` (`422`) на `PATCH /articles/{id}` і `PATCH /articles/{id}/status`. |
| `NFR-02`, §5.4 (JSON body) | Битий JSON і масив замість об’єкта лише на `POST /articles` | Не перевірялися битий JSON і масив на `PATCH /articles/{id}`, `PATCH /articles/{id}/status` і `POST /articles/{id}/comments`. |
| `FR-03`, §5.2 (`PATCH` no-op) | `no-op` тригер лише для `PATCH /articles/{id}/status` | Не перевірялося, що `PATCH /articles/{id}` з тими самими значеннями не виконує `UPDATE` у SQLite. |
| `FR-07`, §5.3 (`write_transaction`) | Трасування `BEGIN IMMEDIATE < SELECT < UPDATE < COMMIT` | Гілка `ROLLBACK` у `app/database.py` (рядки 65–68 у `coverage-t0.json`) мала `0%` покриття. |
| `FR-02`, `AC-02-01`, `NFR-02` | Фільтри по напряму засіяній у БД таблиці | Не тестувалась фільтрація після переходів статусів через API та пріоритет `status=INVALID` разом із валідним `priority=high`. |
| `FR-06`, `US-06`, `FR-07` | Коментар до `PUBLISHED`, `422` для невалідного `author_id`/`text` | Не перевірялось збереження коментаря з апострофом і відновлення **Comment** після перезапуску `create_app`, а також `422` з `detail` саме на `PUBLISHED`. |
| `FR-03`, `AC-03-02`, `D-03` (M2) | `PATCH` `title` + `editor_id: 99` із перевіркою прямо в БД | Не було HTTP-сценарію `PATCH` `priority: "high"` + `editor_id: 999` із повторним `GET /articles/{id}` та `GET /articles`. |

## 2. Таблиця рішень щодо кожної AI-пропозиції з `t-ai-draft.txt`

| ID | Пропозиція | Рішення | Прив’язка | Обґрунтування |
|---|---|---|---|---|
| `AI-01` | Збереження `O'Brien` та SQL-рядка в `title`/`draft` | **Прийнято** | `FR-01`, `FR-07`, M3 | Закриває реальну прогалину точності збереження апострофа та параметризації SQL. |
| `AI-02` | Валідний `MAX_SQLITE_INT` (`2^63 - 1`) → `404` на всіх 5 маршрутах | **Прийнято** | `FR-02`, §5.4 | Підтверджує відсутність `500` на верхній допустимій межі 64-бітного `INTEGER`. |
| `AI-03` | Переповнення `2^63` → `422` на `PATCH` і `PATCH /status` | **Прийнято** | `FR-03`, `FR-04`, `NFR-02` | Доповнює T0 для маршрутів `PATCH`, де overflow раніше не тестувався. |
| `AI-04` | Битий JSON і JSON-масив → `422` (`field: "request"`) на `PATCH`, `PATCH /status`, `POST /comments` | **Прийнято** | `NFR-02`, §5.4 | У T0 це перевірялося лише на `POST /articles`. |
| `AI-05` | No-op `PATCH /articles/{id}` не робить `UPDATE` (тригер) | **Прийнято** | `FR-03`, §5.2 | Підтверджує відсутність зайвого запису при передачі незмінних значень (у тому числі `title` з пробілами навколо поточного). |
| `AI-06` | `ROLLBACK` у `write_transaction` при помилці всередині транзакції | **Прийнято** | `FR-07`, §5.3 | Закриває невідвідані рядки 65–68 `app/database.py` у `coverage-t0.json`. |
| `AI-07` | Фільтрація через API після зміни статусів + `status=INVALID&priority=high` | **Прийнято** | `FR-02`, `AC-02-01`, `NFR-02` | Наскрізна перевірка `matches_status` / `matches_priority` без прямого seed у БД. |
| `AI-08` | Валідація `422` (`detail`) та коментар з апострофом і UTC-часом на `PUBLISHED` | **Прийнято** | `FR-06`, `AC-06-01`, `AC-06-02`, `NFR-02` | Підтверджує, що `PUBLISHED` лишається доступним для коментування з повним контрактом помилок. |
| `AI-09` | `DELETE /articles/{id}` → `204` | **Відхилено** | Поза межами (`requirements.md §1`) | Видалення матеріалів явно заборонено специфікацією ЛР1. |
| `AI-10` | Пагінація `GET /articles?limit=2&offset=1` | **Відхилено** | Поза межами (`requirements.md §1`) | Пагінація явно винесена за межі проєкту. |
| `AI-11` | `POST /articles {"title": "  ні  "}` → `422` | **Відхилено** | Дубль T0 | Вже перевірено в `tests/test_articles.py::test_t02_invalid_title_returns_422_without_saving`. |

## 3. Власні сценарії Андрія (учасник 2)

| ID | Сценарій | Прив’язка | Навіщо додано |
|---|---|---|---|
| `OWN-01` | `POST` (`priority: "low"`, `editor_id: 1`) → `PATCH` (`priority: "high"`, `editor_id: 999`) → `422` → повторний `GET /articles/{id}` і `GET /articles` | `FR-03`, `AC-03-02`, `D-03`, M2 | Пряма HTTP-перевірка сценарію M2 без залежності від прямих SQL-запитів у тесті. |
| `OWN-02` | Повний життєвий цикл `"  O'Brien's column  "`: `DRAFT → IN_REVIEW → PUBLISHED`, перевірка `409` на зворотні переходи та `editor_id: null`, додавання коментаря `"  Source for O'Brien verified.  "` і перевірка збереження **і Article, і Comment** після перезапуску `create_app` | `FR-01`–`FR-07`, `US-07`, `AC-07-01` | У T0 перезапуск перевіряв лише `Article`, без `Comment` і без повного ланцюжка переходів та апострофа. |

## 4. Підсумок перевірок T1

```text
.\.venv\Scripts\python.exe -m pytest --collect-only -q tests/test_lr3_t1.py
13 tests collected

.\.venv\Scripts\python.exe -m pytest -q
187 passed, 1 warning in 19.47s

.\.venv\Scripts\python.exe -m ruff check app tests --select E4,E7,E9,F,I
All checks passed!
```

- Заморожені тести `T0`: не змінювалися (`174` тести).
- Додано `T1`: `13` нових pytest-тестів (`8` прийнятих AI-пропозицій `AI-01`–`AI-08` та `2` власні сценарії `OWN-01`–`OWN-02`).
- Ізоляція БД: усі нові тести використовують `tmp_path`; файл `data/app.db` не створюється.
- `warning`: зовнішній `DeprecationWarning` всередині `starlette.testclient` (`anyio.abc.BlockingPortal`).
- `coverage-t1.json`, `mutation matrix` (`M1`–`M3`) і тег `lab03-verified` виконує Денис (учасник 1) під час інтеграції після PR-рев’ю.
