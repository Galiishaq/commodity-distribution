# Commodity Distribution API

FastAPI backend for tracking petroleum and commodity distribution — operators, warehouses, dispatches, invoicing, and stock reporting.

## Architecture

```
src/distribution/
  domain/          # Pure Python — model, events, commands. Zero ORM imports.
  adapters/        # ORM (classical mapping), repositories, views, security
  service_layer/   # Handlers, message bus, unit of work
  entrypoints/     # FastAPI app, routers, dependencies
  bootstrap.py     # Wires everything together
  config.py        # Reads env vars
```

- **Commands** flow through an async message bus → command handlers → domain aggregates → domain events → event handlers
- **Reads** use raw SQL views (bypassing ORM), injected with an `AsyncSession`
- **Auth**: role-based (admin/staff); humans authenticate via JWT (`Authorization: Bearer`), machines via admin-issued named API keys (`X-API-Key`); first admin bootstrapped with `python -m distribution.management seed_admin`

## Running locally

```bash
cp .env.example .env
# edit .env with your database credentials

docker compose up -d          # starts PostgreSQL
alembic upgrade head          # creates schema

pip install -e ".[dev]"
uvicorn distribution.entrypoints.app:app --reload
```

API docs at http://localhost:8000/docs

## Tests

```bash
pytest                         # unit + integration (aiosqlite) + e2e
pytest tests/unit/             # fast, no DB
pytest tests/integration/      # in-memory SQLite
pytest tests/e2e/              # full HTTP via AsyncClient + SQLite
```

## Key endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/operators` | Admin JWT | Create operator (admin or staff) |
| POST | `/operators/login` | — | Get JWT token |
| GET  | `/operators/me` | JWT | Current operator profile |
| POST | `/api-keys` | Admin JWT | Issue a named API key for integrations |
| GET  | `/api-keys` | Admin JWT | List active API keys |
| DELETE | `/api-keys/{id}` | Admin JWT | Revoke an API key |
| POST | `/customers` | JWT or API key | Register customer |
| POST | `/products` | JWT or API key | Create product |
| POST | `/warehouses` | JWT | Create warehouse |
| POST | `/warehouses/{id}/stock` | JWT | Receive stock into warehouse |
| POST | `/dispatches` | JWT or API key | Create dispatch |
| PATCH | `/dispatches/{id}/transit` | JWT or API key | Mark in transit |
| PATCH | `/dispatches/{id}/delivery` | JWT or API key | Confirm delivery → auto-creates invoice |
| GET  | `/invoices/{id}` | JWT or API key | Invoice with payment history |
| POST | `/invoices/{id}/payments` | JWT or API key | Record payment |
| GET  | `/reports/stock-levels/{warehouse_id}` | JWT or API key | Running stock balance |
| GET  | `/reports/aged-receivables` | JWT or API key | Outstanding invoices by aging bucket |
| GET  | `/reports/dispatch-volume` | JWT or API key | Daily dispatch volumes |
| GET  | `/reports/low-stock` | JWT or API key | Products below threshold |
