# Звіт ЛР2 — Mini Content Publishing Queue

## Мета

Реалізувати FR-01—FR-07 як локальний REST-сервіс із SQLite, перевірити його тестами та застосувати Skill для обмежених AI-патчів.

## Skill v0 → v1

Skill `tracker-slice` збережено у `.agents/skills/tracker-slice/`.

- **Skill v0** (тег `lab02-skill-v0`): виправлено `description` (пряме посилання на `docs/requirements.md` і `docs/api-contract.md`), у `references/slices.md` додано сценарії `T01`—`T16` та посилання зрізу D на цей звіт.
- **Skill v1** (після критичної рецензії ЛР1/ЛР2):
  1. У `references/slices.md` файл `app/database.py` дозволено для всіх зрізів `A–D`, щоб SQL-запити не потрапляли у `services.py` і `routes.py`.
  2. У `SKILL.md` додано обов’язкові перевірки: структура `detail` для `422` (`field`/`reason`) і `404` (`resource`/`id`), верхня межа 64-бітного SQLite `INTEGER` (`MAX_SQLITE_INT`), ізоляція `data/app.db` при імпорті/`pytest --collect-only`, транзакція `BEGIN IMMEDIATE` перед читанням стану та наявність `requestBody` у `/openapi.json`.

## Реалізація та виправлення після рецензії

Реалізовано всі 9 маршрутів REST API (`GET /health`, `GET /editors`, `POST/GET /articles`, `GET/PATCH /articles/{id}`, `PATCH /articles/{id}/status`, `POST/GET /articles/{id}/comments`) із чітким розділенням шарів:

- `app/schemas.py` — Pydantic-моделі тіла запитів (`ArticleCreate`, `ArticlePatchRequest`, `StatusChangeRequest`, `CommentCreate`), сувора валідація типів і меж (`MAX_SQLITE_INT = 2^63 - 1`), уніфікований форматер `format_validation_error`.
- `app/database.py` — єдиний шар із параметризованим SQL та явними транзакціями `BEGIN IMMEDIATE` (`write_transaction`).
- `app/services.py` — бізнес-правила без сирого SQL; обидва предикати `matches_status` і `matches_priority` використовуються у `list_articles`.
- `app/routes.py` — HTTP-маршрути без SQL і без ручного `request.json()`, завдяки чому `/openapi.json` містить повний опис `requestBody` для всіх write-маршрутів.
- `app/main.py` — ініціалізація БД через `lifespan` (`app = create_app(init_db=False)` не створює `data/app.db` під час імпорту та `pytest --collect-only`) і глобальний обробник `RequestValidationError` для контрактного формату `422`.

Також виправлено зауваження до специфікації ЛР1:

- `docs/requirements.md` (`AC-05-02`): додано передумову статусу `непублічний Article (DRAFT або IN_REVIEW)` і зазначено `409` для `PUBLISHED`.
- `docs/requirements.md` (`NFR-02`): розмежовано формат `detail` для `409`/`422` (`field`, `reason`) і `404` (`resource`, `id`).
- `docs/architecture.md`: виправлено кардинальність ER-діаграми з `EDITOR ||--o{ ARTICLE` на `EDITOR |o--o{ ARTICLE`.

## Фактичні перевірки

```text
python -m pytest --collect-only -q
174 tests collected; data/app.db NOT created

python -m pytest -q
174 passed, 1 warning

python -m ruff check app tests --select E4,E7,E9,F,I
All checks passed!
```

Тести використовують тимчасову SQLite-базу (`tmp_path`) і перевіряють: контракт `detail` на всіх `422`-відповідях (зокрема фільтри `priority=HIGH`, `author_id=3`, порожній коментар), схеми `requestBody` у `/openapi.json`, відхилення `id > 2^63 - 1` (`422`), єдину транзакцію `BEGIN IMMEDIATE` при зміні статусу, ізоляцію імпорту `app.main` та обидва предикати `matches_status` / `matches_priority`.

## Мікроексперимент

Додано парну реалізацію `matches_status` (`T15`) поруч із `matches_priority` (`T16`) та інтегровано обидва предикати в `list_articles`. Дані зафіксовані в `docs/experiment-lr2.csv` без вигадування незміряного часу (`total_minutes` лишився порожнім, оскільки первинні заміри під час виконання не велися).
