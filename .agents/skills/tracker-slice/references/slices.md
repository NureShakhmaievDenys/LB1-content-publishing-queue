# Зрізи Mini Content Publishing Queue (v1)

## A. Створення й читання Article

- Дозволені файли: `app/schemas.py`, `app/services.py`, `app/routes.py`, `app/database.py`, `tests/test_articles.py`.
- Читати: `docs/api-contract.md` — POST/GET `/articles`; `docs/requirements.md` — FR-01, FR-02, FR-07, US-01, US-02.
- Сценарії: T01 — створення з default; T02 — межі title після trim; T03 — список, отримання за id і збереження після перезапуску.

## B. PATCH, статуси та призначення Editor

- Дозволені файли: `app/schemas.py`, `app/services.py`, `app/routes.py`, `app/database.py`, `tests/test_articles.py`.
- Читати: `docs/api-contract.md` — PATCH `/articles/{id}` і `/articles/{id}/status`; `docs/requirements.md` — FR-03—FR-05, розділ 5, US-03—US-05.
- Сценарії: T04 — відсутнє поле; T05 — `editor_id: null` і невалідний Editor; T06 — атомарність PATCH; T07 — дозволений, заборонений і повторний перехід статусу.

## C. Коментарі

- Дозволені файли: `app/schemas.py`, `app/services.py`, `app/routes.py`, `app/database.py`, `tests/test_comments.py`.
- Читати: `docs/api-contract.md` — POST/GET `/articles/{id}/comments`; `docs/requirements.md` — FR-06, US-06.
- Сценарії: T08 — валідний коментар і порядок; T09 — порожній text; T10 — відсутній Article; T11 — коментар до `PUBLISHED`.

## D. Фільтри та мікроексперимент

- Дозволені файли: `app/services.py`, `app/routes.py`, `app/database.py`, `tests/test_articles.py`, `tests/test_experiment.py`.
- Читати: `docs/api-contract.md` — GET `/articles`; `docs/requirements.md` — FR-02, US-02; `docs/lab-02.md` — розділ «Мікроексперимент».
- Сценарії: T12 — фільтр `status`; T13 — фільтр `priority`; T14 — логічне AND і порожній результат; T15 — `matches_status`; T16 — `matches_priority`.
