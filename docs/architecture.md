# Архітектура Mini Content Publishing Queue

## Сутності

```mermaid
erDiagram
    EDITOR ||--o{ ARTICLE : assigned_to
    ARTICLE ||--o{ COMMENT : has
    EDITOR ||--o{ COMMENT : authors
```

| Сутність | Поля |
|---|---|
| Editor | id, name |
| Article | id, title, draft, status, priority, editor_id, created_at |
| Comment | id, article_id, author_id, text, created_at |

## Компоненти

```mermaid
flowchart LR
  Client --> Routes
  Routes --> Schemas
  Routes --> Service
  Service --> Database[(SQLite)]
  Service -. ЛР4 .-> AIAdapter[AI adapter]
```

| Компонент | Відповідальність |
|---|---|
| Routes | Перетворює HTTP-запити та результати сервісу на відповіді. |
| Schemas | Перевіряє форму, типи й заборонені поля. |
| Service | Правила статусів, PATCH, фільтрів та існування редактора. |
| Database | SQLite-збереження Article, Comment і довідника Editor. |
| AI adapter | Майбутня ЛР4: отримує рекомендацію, але не записує Article. |

## ADR-01: SQLite і локальний запуск

**Контекст:** навчальний локальний сервіс з невеликим обсягом даних. **Варіанти:** SQLite, PostgreSQL, дані лише в пам’яті. **Рішення:** SQLite. **Причина:** не потребує сервера, зберігає дані після перезапуску, достатня для ЛР. **Наслідок:** не розглядаються багатокористувацька конкуренція, резервування і хмарне розгортання; тести використовують окрему БД.

## ADR-02: AI — окрема рекомендація

**Контекст:** майбутня порада AI не повинна порушити правила редакції. **Варіанти:** автоматично змінювати Article; окремий AI adapter з підтвердженням людини; не готувати інтеграцію. **Рішення:** окремий adapter без запису в Article. **Причина:** контроль лишається в людини, основні операції детерміновані та працюють без LLM. **Наслідок:** ЛР4 потребуватиме контракту рекомендації й обробки недоступного провайдера.
