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
