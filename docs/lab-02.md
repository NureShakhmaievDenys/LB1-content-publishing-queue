# Звіт ЛР2 — Mini Content Publishing Queue

## Мета

Реалізувати FR-01—FR-07 як локальний REST-сервіс із SQLite, перевірити його тестами та застосувати Skill для одного обмеженого AI-патча.

## Skill v0

Skill `tracker-slice` збережено у `.agents/skills/tracker-slice/`. Перед першим комітом реалізації треба зафіксувати тег `lab02-skill-v0` і записати результати 4–6 перевірок вибору Skill.

Під час статичного рев’ю до тегування виявлено й виправлено дві вади: description тепер прямо посилається на `docs/requirements.md` і `docs/api-contract.md`, а `references/slices.md` містить сценарії T01—T16 та посилання зрізу D на цей звіт. Це не замінює фактичні 4–6 перевірок вибору Skill.

## Реалізація та перевірки

Створено базовий каркас: SQLite-ініціалізація, фіксований довідник Editor, `GET /health`, `GET /editors` і фабрика `create_app(db_path)`. Тести використовують `tmp_path`, а не `data/app.db`.

Фактичні перевірки базового каркаса:

```text
python -m pytest tests -q
3 passed

python -m ruff check app tests --select E4,E7,E9,F,I
All checks passed!
```

Після реалізації зрізів A–D сюди додаються їхні результати, AI-draft і зміни Skill v0 → v1.

## Мікроексперимент

Порівнюються `matches_status` без AI та `matches_priority` з AI. Фактичні вимірювання записуються в `docs/experiment-lr2.csv`; з двох задач не робляться статистичні висновки.

