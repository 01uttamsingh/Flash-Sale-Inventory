# Flash Sale Inventory API — Backend

A production-grade REST API for high-concurrency flash sales with **zero overselling guarantee**.

> All Docker commands are run from the **project root** (`Flash-Sale-Inventory/`), not this directory.
> See the [root README](../README.md) for full setup and run instructions.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.11+ |
| Framework | Django 5.x + Django REST Framework |
| Auth | JWT (`djangorestframework-simplejwt`) |
| Database | PostgreSQL 16 |
| Cache / Rate Limiting | Redis 7 (`django-redis`) |
| Containerisation | Docker + Docker Compose |
| Testing | `pytest`, `pytest-django`, `factory-boy` |
| Load Testing | `Locust` |
| API Docs | `drf-spectacular` (Swagger UI + ReDoc) |

---

## Project Structure

```
Backend/
├── apps/
│   ├── users/          # Custom User model, JWT auth endpoints
│   ├── inventory/      # Product, FlashSale models + Redis caching
│   └── orders/         # Order model, atomic checkout service, idempotency
├── config/
│   └── settings/       # base.py, local.py, prod.py
├── load_tests/
│   └── locustfile.py   # 200-user concurrent load simulation
├── tests/
│   ├── conftest.py
│   ├── test_unit.py
│   ├── test_integration.py
│   ├── test_concurrency.py
│   └── test_idempotency.py
├── .env                # Local environment variables (copy from .env.example)
├── .env.example
├── .env.prod.example
├── requirements.txt    # All dependencies
├── manage.py
└── pytest.ini
```

---

## Environment Variables

Copy `.env.example` to `.env` and adjust as needed:

```env
DJANGO_SETTINGS_MODULE=config.settings.local
SECRET_KEY=change-me-in-production
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1

POSTGRES_DB=flashsale_db
POSTGRES_USER=flashsale_user
POSTGRES_PASSWORD=flashsale_pass
POSTGRES_HOST=db
POSTGRES_PORT=5432

REDIS_URL=redis://redis:6379/1
```

---

## API Endpoints

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/auth/register/` | Public | Register a new user |
| `POST` | `/api/v1/auth/token/` | Public | Obtain JWT access + refresh tokens |
| `POST` | `/api/v1/auth/token/refresh/` | Public | Refresh JWT access token |
| `GET` | `/api/v1/products/` | Public | List active products (Redis cached) |
| `GET` | `/api/v1/products/{id}/` | Public | Product detail + active flash sale |
| `POST` | `/api/v1/products/` | Admin | Create a product |
| `POST` | `/api/v1/flash-sales/` | Admin | Schedule a flash sale |
| `POST` | `/api/v1/orders/checkout/` | User | Purchase item (requires `Idempotency-Key` header) |
| `GET` | `/api/v1/orders/` | User | List authenticated user's orders |
| `GET` | `/api/v1/health/` | Public | DB + Redis health check |

### Checkout Example

```http
POST /api/v1/orders/checkout/
Authorization: Bearer <access_token>
Idempotency-Key: 550e8400-e29b-41d4-a716-446655440000
Content-Type: application/json

{
  "product_id": "<uuid>",
  "quantity": 1
}
```

---

## Running Tests

> Run from the **project root** (`Flash-Sale-Inventory/`)

```bash
# All tests
docker compose run --rm web pytest

# With coverage
docker compose run --rm web pytest --cov=apps --cov-report=term-missing

# Specific files
docker compose run --rm web pytest tests/test_concurrency.py tests/test_idempotency.py -v
```

### Test Suite Summary

| File | Tests | Coverage |
|---|---|---|
| `test_unit.py` | 10 | Model constraints, serializer validation, flash sale time windows |
| `test_integration.py` | 15 | Auth flow, product CRUD, checkout, cache hit/invalidation |
| `test_concurrency.py` | 1 | 20 threads × 5 stock → exactly 5 succeed, 0 oversell |
| `test_idempotency.py` | 2 | Same key × 5 threads → 1 order, stock deducted once |

---

## Load Testing (Locust)

> Run from the **project root** (`Flash-Sale-Inventory/`)

```bash
# Start Locust UI
docker compose --profile load-test up locust
```

Open `http://localhost:8089`, set **200 users**, **20 spawn rate**, host `http://web:8000`.

```bash
# Run headless (CI)
docker compose run --rm locust \
  locust -f load_tests/locustfile.py \
  --host=http://web:8000 \
  --users=200 --spawn-rate=20 \
  --run-time=60s --headless \
  --csv=load_tests/results/report
```

---

## Key Engineering Decisions

### Zero Overselling
Every checkout wraps the stock deduction in `transaction.atomic()` with `select_for_update()` to row-lock the product. No two transactions can deduct stock simultaneously.

### Idempotency
Every `POST /checkout/` requires an `Idempotency-Key` UUID header. Duplicate requests return the existing order (`200 OK`) without touching stock.

### Redis Caching
Product list and detail endpoints are cached in Redis for 60 seconds. Cache is invalidated on every stock change, product create, or flash sale create/update.

### Rate Limiting
- Anonymous users: `30/minute` (Redis-backed)
- Authenticated checkout: `10/minute` per user (Redis-backed)
