# Backend conventions

This document is the reference for the `app/` package. The refactoring of
`app/repositories` is migrating the code towards it step by step: code that
does not follow it yet is legacy, not a counter-example.

## 1. Layers

```
routers  ->  services  ->  repositories  ->  models
                 |               |
                 +-> domain <----+
                 +-> serializers -> schemas
```

| Layer | Folder | Responsibility | May import |
|---|---|---|---|
| Routers | `app/routers` | HTTP only: parse the request, call **one** service function, return its result. | `services`, `schemas`, `api.deps` |
| Services | `app/services` | Orchestration: resolve entities, apply domain rules, write, **commit**, serialize. | `repositories`, `domain`, `serializers`, `schemas`, `models` |
| Repositories | `app/repositories` | Data access: SQL statements, access predicates, loading options. | `models`, `domain` |
| Domain | `app/domain` | Pure business rules and computations. No I/O. | `models` enums, standard library, `dateutil` |
| Serializers | `app/serializers` | Map ORM objects to Pydantic response models. | `models`, `schemas`, `domain` |

### Hard rules

- `domain/` never imports `sqlalchemy.orm.Session`, `fastapi` or `starlette`.
- `repositories/` never call `db.commit()` and never raise `HTTPException`.
  They may `flush()` when a generated id is required.
- Only `services/` commit. One service call = one database transaction.
- `schemas/` never import from `repositories/` or `services/`.
- A function prefixed with `_` is private to its module and is never imported
  elsewhere. If another module needs it, make it public.
- Time is injected: domain and service functions that depend on "today" take a
  `today: date` parameter (defaulting to `date.today()` only at the service
  boundary).

## 2. Errors

Domain errors live in `app/domain/errors.py` and are translated to HTTP by the
exception handlers of `app/api/errors.py`, registered in `app/main.py`.

| Exception | HTTP status | When |
|---|---|---|
| `NotFoundError` | 404 | Entity missing **or not accessible**. Never 403: someone else's data must be indistinguishable from missing data. |
| `ConflictError` | 409 | State forbids the operation (archived account, duplicate revision date, ...). |
| `InvalidInputError` | 422 | Input is well-formed but violates a business rule. |

## 3. Naming

| Prefix | Meaning | Example |
|---|---|---|
| `find_*` | Returns the entity or `None`. | `find_user_by_email` |
| `get_*` | Returns the entity or raises `NotFoundError`. | `get_accessible_account` |
| `list_*` | Returns a collection (paginated or not). | `list_transactions` |
| `create_*` / `update_*` / `delete_*` / `archive_*` | Write operations (services). | `archive_account` |
| `build_*` | Builds objects in memory. **No I/O.** | `build_entry_postings` |
| `select_*` | Returns an **unexecuted** SQLAlchemy statement. | `select_accessible_transaction_ids` |
| `can_access_*` | SQL predicate (`ColumnElement[bool]`) for access control. | `can_access_transaction` |
| `load_*` | Executes a query and returns an intermediate structure (dict, rows). | `load_group_names` |
| `serialize_*` | ORM object -> Pydantic model. | `serialize_transaction` |
| `ensure_*` | Validates and raises a domain error, returns nothing. | `ensure_valid_period` |
| `*_expr` | Reusable SQL column expression. | `display_amount_expr` |

Other rules:

- Public identifiers exposed by the API are `public_id: UUID`; internal ids
  (`id: int`) never leave the service layer. Suffix `_by_id` is not used.
- Parameters holding a public UUID are named `<entity>_public_id`.
- Batch functions use the plural: `create_transactions(items)`.
- Module names are plural for entity modules (`accounts.py`, `transactions.py`).

## 4. Access control

- Accounts are shared: a user can access an account if they are one of its
  `AccountHolder`s.
- A transaction is accessible if one of its account postings belongs to an
  accessible account. `created_by_id` is an audit field, **not** an access rule.
- A recurring transaction follows the same rule as a transaction.
- A category or category group is accessible if it is a system one
  (`CategorySource.SYSTEM`) or owned by the user.
- All predicates live in `app/repositories/access.py`. No module rewrites them.

## 5. Localization

- The locale is **required** on every request returning translated content;
  there is no server-side default locale.
- When a translation is missing for the requested locale, fall back to
  `FALLBACK_LOCALE = "en-US"` (defined once, in `app/domain/i18n.py`).
- Translation picking goes through `domain.i18n.pick_translation`; no module
  implements its own lookup.

## 6. Responses

- Services return Pydantic models, never raw `dict`s.
- Prefer `model_config = ConfigDict(from_attributes=True)` on response schemas;
  write an explicit `serialize_*` function only when the mapping is not 1:1
  (postings decomposition, translations, computed fields).

## 7. SQLAlchemy

- SQLAlchemy 2.0 style only: `select()`, `db.scalar()`, `db.scalars()`,
  `db.execute()`. No `db.query()`.
- Enums are compared with their Python member (`CategorySource.SYSTEM`), never
  with a string literal.
- Eager-loading options are defined once per aggregate (e.g.
  `transaction_load_options()`) and reused.

## 8. Tests

```
tests/
  unit/          # domain/ and serializers/, no database
  integration/   # repositories/ and services/, real PostgreSQL
  api/           # routers, through TestClient
```

- Integration tests need a real PostgreSQL (the app relies on `pg_trgm`,
  `percentile_cont`, `date_trunc`); each test runs in a transaction rolled
  back at teardown.
- Every bug fix comes with a test reproducing it.
- `tests/unit/test_architecture.py` enforces the layer dependency rules above and
  that only services commit: extend it rather than bypass it.

## 9. Commits

Conventional commits, in English: `type(scope): summary`.
Types: `feat`, `fix`, `refactor`, `perf`, `test`, `docs`, `chore`.
Scope: the module concerned (`transaction`, `recurring`, `analytics`, ...).