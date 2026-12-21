# ЛР3 — картка мутації M1 (повторне відкриття PUBLISHED)

- **Учасник:** Зьома Гліб Ярославович (4)
- **R0:** `lab02-implemented`, коміт `e904b85`
- **M1:** коміт `0152e15`, гілка `hlib-lr3-m1-status` (дефектний код не мерджиться в `main`)
- **T0:** тести з `e904b85`; **T1:** тести з `a86ed85` (`andrii-lr3-tests`)
- **Середовище:** Python 3.14.4, pytest 9.2.0
- **Вимоги:** FR-04, US-04, AC-04-02, D-01, `docs/requirements.md` §5.1

## Мутація

У `app/services.py` змінено один рядок `ALLOWED_STATUS_TRANSITIONS`:

```diff
-    "PUBLISHED": frozenset({"PUBLISHED"}),
+    "PUBLISHED": frozenset({"DRAFT", "IN_REVIEW", "PUBLISHED"}),
```

## Контрольний запит (окремо від T0/T1)

| Дія | R0 | M1 |
|---|---|---|
| `PATCH /status`: PUBLISHED → DRAFT | `409` | `200` |
| Статус у повторному GET | `PUBLISHED` | `DRAFT` |
| `PATCH /status`: PUBLISHED → IN_REVIEW | `409` | `200` |
| Статус у повторному GET | `PUBLISHED` | `IN_REVIEW` |

## Прогони

| Код | T0 | T1 |
|---|---|---|
| R0 | 174 passed | 187 passed |
| M1 | 2 failed, 172 passed | 3 failed, 184 passed |

**M1 виявлено T0: так. M1 виявлено T1: так.**

T0 і T1 виявляють M1 тестами `test_status_transition_matrix_3x3[PUBLISHED-DRAFT-409]` та
`test_status_transition_matrix_3x3[PUBLISHED-IN_REVIEW-409]` (сценарій T07, відповідник T10 методички):
очікувано `409`, фактично `200`. У T1 додатково падає
`test_own02_editorial_lifecycle_and_comment_survive_restart`.

Логи: `m1-r0-control.txt`, `m1-r0-t0.txt`, `m1-r0-t1.txt`, `m1-mutant-control.txt`,
`m1-mutant-t0.txt`, `m1-mutant-t1.txt`.

## Гіпотеза та висновок

- **Симптом:** `PATCH /articles/{id}/status` для `PUBLISHED` повертає `200` замість `409`, а GET показує новий статус.
- **Порушено:** FR-04, AC-04-02, D-01 (`PUBLISHED` — фінальний стан).
- **Гіпотеза (сформульована AI на запит учасника, а не самостійно):** `update_article_status` у `app/database.py` порівнює новий статус із дозволеними для поточного; отже, зайві значення є в рядку `PUBLISHED` таблиці `ALLOWED_STATUS_TRANSITIONS` у `app/services.py`.
- **Підтвердження:** зміна лише цього рядка повертає `409`, а ті самі тести проходять.

## Виправлення зі Skill `tracker-slice` v1 (зріз B)

Режим: Claude Code, агентний; `SKILL.md` і `slices.md` v1 прочитано вручну, автоактивації не було.
Коміт `45496f0`:

```diff
-    "PUBLISHED": frozenset({"DRAFT", "IN_REVIEW", "PUBLISHED"}),
+    "PUBLISHED": frozenset({"PUBLISHED"}),
```

Після патча `app/` і `tests/` збігаються з R0; тести та їхні очікування не змінювалися.

## Fail → fix → pass

| Перевірка | R0 `e904b85` | M1 `0152e15` | Після виправлення `45496f0` |
|---|---|---|---|
| PUBLISHED → DRAFT / IN_REVIEW | `409` / `409` | `200` / `200` | `409` / `409` |
| Статус після GET | `PUBLISHED` | `DRAFT` / `IN_REVIEW` | `PUBLISHED` |
| Матриця 3×3 і `own02` | passed | 3 failed | 10 passed |
| Повний T1 | 187 passed | 3 failed, 184 passed | 187 passed, повторно 187 passed |

Ruff: `All checks passed!`. Логи: `m1-fixed-control.txt`, `m1-fixed-target.txt`,
`m1-fixed-t1-run1.txt`, `m1-fixed-t1-run2.txt`, `m1-fixed-ruff.txt`. Перевірки запускав агент.
