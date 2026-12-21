# LR4 — результат офлайн-оцінювання

Команда: `python scripts/evaluate_triage.py`.

Набір `data/triage-test.jsonl` містить 20 синтетичних записів. Режим `disabled` не викликає provider (`provider_calls: 0`) і фіксує `source: rule_based`, `fallback_used: true`, `error_code: disabled` для кожного запису.

| Метрика | Значення |
|---|---:|
| Category accuracy | 20 / 20 = 1.00 |
| Priority accuracy | 20 / 20 = 1.00 |
| Both accuracy | 20 / 20 = 1.00 |
| Hit@2 | 20 / 20 = 1.00 |

Переглянуті вручну summaries: `TRI-01`, `TRI-06`, `TRI-11`, `TRI-16`, `TRI-19`. Вони не містять вигаданих фактів поза відповідним описом і лишаються лише рекомендаціями для людини.
