# Mini Content Publishing Queue

Локальний REST-сервіс для ведення черги редакційних матеріалів. Реалізовано SQLite API, автоматичні тести й офлайн-рекомендації triage для Article.

## Локальний запуск

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install fastapi uvicorn pydantic httpx pytest ruff
python -m uvicorn app.main:app --reload --host 127.0.0.1
```

Після запуску документація API доступна за адресою `http://127.0.0.1:8000/docs`.

## Перевірки

```powershell
python -m pytest -q
python -m ruff check app tests --select E4,E7,E9,F,I
python scripts/evaluate_triage.py
```

Тести використовують окрему тимчасову SQLite-базу й не торкаються `data/app.db`. `POST /articles/{id}/triage` не потребує ключа API або інтернету: за замовчуванням застосовуються локальні правила й `data/category_cards.json`.

## Що здати

1. `docs/requirements.md` — вимоги, user stories, NFR, контракт даних, правила PATCH і статусів.
2. `docs/architecture.md` — модель сутностей, компоненти та ADR.
3. `docs/api-contract.md` — REST API з прикладами та кодами помилок.
4. `docs/traceability.csv` — зв’язок FR → US/AC → API → майбутній тест.
5. `docs/ai-log.md` — особистий, правдивий AI-лог Шахмаєва Дениса Олександровича; інші учасники використовують окремі шаблони в `docs/ai-logs/`.
6. `docs/lab-01.md` — короткий звіт.
7. `docs/team-plan.md` — розподіл роботи на п’ятьох і порядок рев’ю.

Після узгодження створіть Git-тег `lab01-spec` або зафіксуйте commit hash у звіті.
