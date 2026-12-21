# ЛР3 — Звіт щодо контрольованої мутації M2 (атомарність PATCH)

- **Автор:** Коваленко Максим Вікторович (учасник 3)
- **Базова версія R0:** тег `lab02-implemented`, коміт `e904b85`
- **Гілка мутації:** `maksym-lr3-m2-atomicity` (створена від `lab02-implemented`)
- **Пов’язані вимоги:** `FR-03`, `FR-05`, `FR-07`, `AC-03-02`, `D-03`, `docs/requirements.md` §5.2–§5.3

> **Примітка щодо інтеграції:** навмисно дефектний код мутації M2 існує лише в гілці `maksym-lr3-m2-atomicity` і не мерджиться в `main`.

---

## 1. Опис контрольованого дефекту M2

- **Нормальна поведінка R0:** `PATCH /articles/{id}` із валідним `priority` та неіснуючим `editor_id: 999` повертає `422` (`{"detail":{"field":"editor_id","reason":"must be one of: 1, 2, null"}}`); повторний `GET /articles/{id}` підтверджує, що жодне поле (`priority`, `title`, `draft`, `editor_id`) у SQLite не змінилося.
- **Навмисно зламана поведінка M2:**
  1. У `app/schemas.py` (`ArticlePatchRequest.check_editor_id`) перевірку існування `editor_id` у довіднику перенесено з рівня Pydantic-схеми на рівень БД (у схемі лишається тільки перевірка типу `int | None`).
  2. У `app/database.py` (`update_article_fields`) оновлення полів, відмінних від `editor_id` (`title`, `draft`, `priority`), виконується й **комітиться в окремій транзакції** `write_transaction` **до** перевірки існування `editor_id` у таблиці `editors`.
  3. У результаті `PATCH /articles/{id}` усе одно повертає `422`, але `priority` (та інші валідні поля з тіла PATCH) уже збережено у SQLite.

### Патч M2 (`git diff app/schemas.py app/database.py`)

```diff
diff --git a/app/database.py b/app/database.py
index bcf75a4..c418d85 100644
--- a/app/database.py
+++ b/app/database.py
@@ -159,7 +159,10 @@ def update_article_fields(
     article_id: int,
     updates: Mapping[str, str | int | None],
 ) -> tuple[str, dict[str, Any] | None]:
-    """Atomically validate state and patch article fields inside one transaction."""
+    """M2 controlled mutation: non-atomic PATCH commits fields before editor check."""
+    non_editor_updates = {
+        key: value for key, value in updates.items() if key != "editor_id"
+    }
     with write_transaction(db_path) as connection:
         row = connection.execute(
             f"SELECT {ARTICLE_COLUMNS} FROM articles WHERE id = ?",
@@ -169,20 +172,38 @@ def update_article_fields(
             return ("not_found", None)
         if row["status"] == "PUBLISHED":
             return ("published", None)
-        if "editor_id" in updates and updates["editor_id"] is not None:
-            editor = connection.execute(
-                "SELECT id FROM editors WHERE id = ?",
-                (updates["editor_id"],),
-            ).fetchone()
-            if editor is None:
-                return ("invalid_editor", None)
-        if all(row[key] == value for key, value in updates.items()):
-            return ("ok", dict(row))
-        assignments = ", ".join(_PATCH_ASSIGNMENTS[key] for key in updates)
-        connection.execute(
-            f"UPDATE articles SET {assignments} WHERE id = ?",
-            [*updates.values(), article_id],
-        )
+        if non_editor_updates and not all(
+            row[key] == value for key, value in non_editor_updates.items()
+        ):
+            assignments = ", ".join(
+                _PATCH_ASSIGNMENTS[key] for key in non_editor_updates
+            )
+            connection.execute(
+                f"UPDATE articles SET {assignments} WHERE id = ?",
+                [*non_editor_updates.values(), article_id],
+            )
+
+    with write_transaction(db_path) as connection:
+        row = connection.execute(
+            f"SELECT {ARTICLE_COLUMNS} FROM articles WHERE id = ?",
+            (article_id,),
+        ).fetchone()
+        if row is None:
+            return ("not_found", None)
+        if "editor_id" in updates:
+            editor_id = updates["editor_id"]
+            if editor_id is not None:
+                editor = connection.execute(
+                    "SELECT id FROM editors WHERE id = ?",
+                    (editor_id,),
+                ).fetchone()
+                if editor is None:
+                    return ("invalid_editor", None)
+            if row["editor_id"] != editor_id:
+                connection.execute(
+                    "UPDATE articles SET editor_id = ? WHERE id = ?",
+                    (editor_id, article_id),
+                )
         updated = connection.execute(
             f"SELECT {ARTICLE_COLUMNS} FROM articles WHERE id = ?",
             (article_id,),
diff --git a/app/schemas.py b/app/schemas.py
index fd15c1f..57dde3d 100644
--- a/app/schemas.py
+++ b/app/schemas.py
@@ -107,7 +107,11 @@ class ArticlePatchRequest(BaseModel):
     @field_validator("editor_id", mode="before")
     @classmethod
     def check_editor_id(cls, value: Any) -> int | None:
-        return _editor(value)
+        if value is None:
+            return None
+        if isinstance(value, bool) or not isinstance(value, int):
+            raise ValueError("must be one of: 1, 2, null")
+        return value
```

---

## 2. Контрольний доказ зміни поведінки (`POST` → `PATCH 422` → повторний `GET`)

Перевірка виконана через `fastapi.testclient.TestClient` на ізольованій тимчасовій базі SQLite (`tmp_path` / `tempfile.mkdtemp()`):

```text
POST /articles {"title": "Atomicity M2 check", "priority": "low", "editor_id": 1}
-> 201 {"id": 1, "title": "Atomicity M2 check", "draft": "", "status": "DRAFT", "priority": "low", "editor_id": 1, "created_at": "2026-12-21T09:39:45Z"}

PATCH /articles/1 {"priority": "high", "editor_id": 999}
-> 422 {"detail": {"field": "editor_id", "reason": "must be one of: 1, 2, null"}}

GET /articles/1
-> 200 {"id": 1, "title": "Atomicity M2 check", "draft": "", "status": "DRAFT", "priority": "high", "editor_id": 1, "created_at": "2026-12-21T09:39:45Z"}
```

**Висновок контрольної перевірки:** клієнт отримав `422` через неіснуючий `editor_id: 999`, але повторний `GET /articles/1` показав `"priority": "high"` замість `"low"`. Дефект неатомарного часткового запису відтворено точно.

---

## 3. Результати заморожених наборів T0 і T1 на мутації M2

### 3.1. Заморожений набір T0 (`lab02-implemented`, 174 тести)

Команда: `python -m pytest -q --tb=short`

```text
FAILED tests/test_articles.py::test_patch_is_atomic_when_one_field_is_invalid
1 failed, 173 passed in 6.27s
```

Деталі падіння:

```text
tests\test_articles.py:383: in test_patch_is_atomic_when_one_field_is_invalid
    assert _fetch_article(db_path, article_id) == before
E   Differing items:
E   {'title': 'Valid new title'} != {'title': 'Original title'}
```

- **T0 виявив M2:** **Так (Killed)** — 1 цільовий тест атомарності впав, решта 173 тести пройшли (мутація точкова й не ламає сторонні сценарії).
- **Ruff (`python -m ruff check app tests --select E4,E7,E9,F,I`):** `All checks passed!`

### 3.2. Заморожений набір T1 (`T0` + `tests/test_lr3_t1.py` з `origin/andrii-lr3-tests`, 187 тестів)

Команда: `python -m pytest -q --tb=short` (із незміненим `tests/test_lr3_t1.py` з коміту `a86ed85`)

```text
FAILED tests/test_articles.py::test_patch_is_atomic_when_one_field_is_invalid
FAILED tests/test_lr3_t1.py::test_own01_mixed_patch_priority_and_editor_999_leaves_get_unchanged
2 failed, 185 passed in 6.99s
```

Деталі падіння в T1:

```text
tests\test_lr3_t1.py:331: in test_own01_mixed_patch_priority_and_editor_999_leaves_get_unchanged
    assert after_get.json()["priority"] == "low"
E   AssertionError: assert 'high' == 'low'
```

- **T1 виявив M2:** **Так (Killed)** — дефект зловили як базовий тест `T0` (через пряму перевірку SQLite), так і новий HTTP-тест `OWN-01` із `T1` (через `PATCH` із `priority: "high"` + `editor_id: 999` та повторний `GET /articles/{id}`).

### 3.3. Рядок для матриці мутацій у `docs/lab-03.md`

| Мутація | T0 виявив | T1 виявив | Доказ |
|---|---:|---:|---|
| M2 — частковий PATCH | Так (1/174 failed) | Так (2/187 failed) | Гілка `maksym-lr3-m2-atomicity`; `PATCH {"priority":"high","editor_id":999}` → `422`, але повторний `GET` повертає `"priority":"high"`; падають `test_patch_is_atomic_when_one_field_is_invalid` (T0) і `test_own01_mixed_patch_priority_and_editor_999_leaves_get_unchanged` (T1). |

---

## 4. Пояснення транзакційного виправлення (повернення до R0)

Причина дефекту M2 полягає у двох порушеннях контракту `requirements.md §5.3` та `D-03`:

1. **Відсутність повної попередньої валідації тіла запиту:** перевірка допустимості `editor_id` не виконана до звернення до БД.
2. **Розрив однієї операції PATCH на дві окремі транзакції:** перша транзакція `write_transaction` виконує `COMMIT` для `priority` / `title` / `draft` до того, як перевірено існування `editor_id` у таблиці `editors`. Тому подальший `return ("invalid_editor", None)` уже не може відкотити збережені зміни.

**Коректне транзакційне виправлення (як реалізовано у базовій версії R0 `e904b85`):**

1. **Повна валідація до запису:** у `app/schemas.py` (`ArticlePatchRequest.check_editor_id`) викликати `_editor(value)`, щоб невалідний `editor_id` відхилявся з `422` ще до відкриття транзакції SQLite (дотримання порядку перевірок `422 → 404 → 409`).
2. **Єдина транзакція `BEGIN IMMEDIATE`:** у `app/database.py` (`update_article_fields`) виконувати читання поточного `Article`, перевірку `not_found`, `status == "PUBLISHED"`, перевірку існування `editor_id` у таблиці `editors` та єдиний параметризований `UPDATE articles SET ... WHERE id = ?` **всередині одного контексту `with write_transaction(db_path)`**. Якщо будь-яка перевірка завершується помилкою, `UPDATE` не виконується (а при винятку `write_transaction` автоматично виконує `ROLLBACK`), гарантуючи атомарність операції.
3. **Підтвердження на R0 (`e904b85`):** `python -m pytest -q` → `174 passed` (для T0) та `187 passed` (для T1); повторний `GET /articles/{id}` після `422` зберігає незмінний стан `"priority": "low"`.
