---
name: outreacher-fastapi-modules
description: >-
  Outreacher FastAPI modular monolith conventions. Use when creating or editing
  API modules under backend/app/modules/, routers, services, repositories,
  schemas, auth dependencies, or AppError handling.
---

# Outreacher FastAPI Module Architecture

Follow the repository's layered feature-module layout under `backend/app/modules/<feature>/`:

```text
app/modules/<feature>/
├── __init__.py
├── models.py       # SQLModel table=True DB entities
├── schemas.py      # SQLModel API request/response contracts
├── repository.py   # Pure SQLModel Session persistence & queries
├── service.py      # Business logic, permissions, AppError, post-commit job enqueueing
└── router.py       # Thin APIRouter endpoints delegating to <Feature>Service
```

## Step-by-Step Workflow for Adding or Updating a Module

1. **Schemas (`schemas.py`)**:
   - Inherit from `SQLModel` (do not use `...` defaults for required fields).
   - Separate public/input shapes (`*Base`, `*Create`, `*Update`, `*Public`, `*sPublic`) from DB table columns like `hashed_password`.
2. **Models (`models.py`)**:
   - Define `class <Entity>(<Entity>Base, table=True):` with `uuid.UUID` primary keys (`Field(default_factory=uuid.uuid4, primary_key=True)`) and UTC timestamps via `datetime.now(UTC)`.
3. **Repository (`repository.py`)**:
   - Accept `session: Session` in `__init__(self, session: Session) -> None`.
   - Keep queries in `repository.py` using `sqlmodel.select`, `col`, `func`, `self.session.exec(...)`, `self.session.get(...)`, `save()`, and `delete()`.
   - `save()` adds, commits, refreshes, and returns the entity.
4. **Service (`service.py`)**:
   - Accept `session: Session`, instantiate `<Feature>Repository(session)`.
   - Enforce business rules and resource authorization here (compare `user != current_user and not current_user.is_superuser`).
   - Raise `AppError(status_code, code, message)` from `app.core.exceptions` with stable snake_case `code` strings (e.g., `"user_not_found"`, `"insufficient_permissions"`). Do not raise `HTTPException` directly in services.
   - Use `model.sqlmodel_update(data.model_dump(exclude_unset=True))` for partial updates.
5. **Router (`router.py`) & Registration (`app/api/router.py`)**:
   - Declare `router = APIRouter(prefix="/<feature>", tags=["<feature>"])`.
   - **Important**: `app/main.py` sets `custom_generate_unique_id` to `f"{route.tags[0]}-{route.name}"`. Every route **must** belong to a router/operation with a non-empty `tags` list so OpenAPI generation does not crash with `IndexError`.
   - Use dependency type aliases from `app/api/deps.py`: `SessionDep`, `CurrentUser`, `TokenDep`, and `dependencies=[Depends(get_current_active_superuser)]` for admin endpoints.
   - Prefer `def` endpoints for sync SQLModel/blocking work; use `async def` only when awaiting async operations (such as `enqueue_*` Taskiq calls).
   - Register the router in `app/api/router.py` via `api_router.include_router(<feature>_router)`.

## Auth & Error Contract Notes

- Auth uses HTTP-only cookies (`settings.SESSION_COOKIE_NAME`) via `APIKeyCookie(auto_error=False)` in `app/api/deps.py` and `pwdlib` (`Argon2Hasher`, `BcryptHasher`) in `app/core/security.py`.
- `app/main.py` registers global handlers for `AppError`, `RequestValidationError`, `StarletteHTTPException`, and `Exception`, returning `ErrorResponse(code, message, details)`.
- `ERROR_RESPONSES` on `FastAPI(...)` already documents `400, 401, 403, 404, 409, 422, 500 -> ErrorResponse` globally.

## Verification

- Confirm all new routes have `tags`, explicit return types or `response_model`, and unique function names (`route.name`).
- Run `uv run bash scripts/lint.sh` from `backend/`.
