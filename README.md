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
- **Auth**: API key via `X-API-Key` header; JWT returned on login (for future use)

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

| Method | Path | Description |
|--------|------|-------------|
| POST | `/operators` | Register operator |
| POST | `/operators/login` | Get JWT token |
| GET  | `/operators/me` | Profile (API key auth) |
| POST | `/customers` | Register customer |
| POST | `/products` | Create product |
| POST | `/warehouses` | Create warehouse |
| POST | `/warehouses/{id}/stock` | Receive stock |
| POST | `/dispatches` | Create dispatch |
| PATCH | `/dispatches/{id}/transit` | Mark in transit |
| PATCH | `/dispatches/{id}/delivery` | Confirm delivery → auto-creates invoice |
| GET  | `/invoices/{id}` | Invoice with payment history |
| POST | `/invoices/{id}/payments` | Record payment |
| GET  | `/reports/stock-levels/{warehouse_id}` | Running stock balance |
| GET  | `/reports/aged-receivables` | Outstanding invoices by aging bucket |
| GET  | `/reports/dispatch-volume` | Daily dispatch volumes |
| GET  | `/reports/low-stock` | Products below threshold |
