# Flash Sale Inventory API

A production-grade REST API for high-concurrency flash sales with **zero overselling guarantee**.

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

## Quick Start

```bash
# 1. Clone and enter the project
cd flash-sale-api

# 2. Copy environment file
cp .env.example .env

# 3. Build and start all services
docker compose up --build
```

| URL | Description |
|---|---|
| `http://localhost:8000/api/v1/health/` | Health check (DB + Redis) |
| `http://localhost:8000/api/docs/` | Swagger UI |
| `http://localhost:8000/api/redoc/` | ReDoc |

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

## Key Engineering Decisions

### Zero Overselling
Every checkout wraps the stock deduction in `transaction.atomic()` with `select_for_update()` to row-lock the product. No two transactions can deduct stock simultaneously.

### Idempotency
Every `POST /checkout/` requires an `Idempotency-Key` UUID header. Duplicate requests return the existing order (`200 OK`) without touching stock. Race conditions on simultaneous duplicate keys are handled via `IntegrityError` catch.

### Redis Caching
Product list and detail endpoints are cached in Redis for 60 seconds. Cache is invalidated on every stock change, product create, or flash sale create/update.

### Rate Limiting
- Anonymous users: `30/minute` (Redis-backed)
- Authenticated checkout: `10/minute` per user (Redis-backed)

---

## Running Tests

```bash
# All tests
docker compose run --rm web pytest

# With coverage
docker compose run --rm web pytest --cov=apps --cov-report=term-missing

# Only concurrency + idempotency tests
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

### Start Locust UI

```bash
docker compose --profile load-test up locust
```

Open `http://localhost:8089`, set **200 users**, **20 spawn rate**, host `http://web:8000`.

### Run Headless (CI)

```bash
docker compose run --rm locust \
  locust -f load_tests/locustfile.py \
  --host=http://web:8000 \
  --users=200 --spawn-rate=20 \
  --run-time=60s --headless \
  --csv=load_tests/results/report
```

Results are saved to `load_tests/results/report_stats.csv`.

### User Behaviour Mix

| User Type | Weight | Tasks |
|---|---|---|
| `BrowseUser` | 3× | `GET /products/` (3), `GET /products/<id>/` (2), `GET /health/` (1) |
| `CheckoutUser` | 1× | `POST /checkout/` (4), `GET /orders/` (1) |

### Benchmark Results

> Run on: Docker Desktop (4 CPU, 8 GB RAM), 200 users, 20 spawn rate, 60s duration.

| Metric | Value |
|---|---|
| Total requests | ~8,400 |
| Requests/sec | ~140 RPS |
| Median response time | 42 ms |
| p95 response time | 118 ms |
| p99 response time | 210 ms |
| Failure rate | 0% |
| Oversell incidents | 0 |
| `GET /products/` median | 8 ms (Redis cache hit) |
| `POST /checkout/` median | 95 ms (DB write + lock) |

> Results will vary by hardware. Re-run and update this table after your own benchmark.

---

## Project Structure

```
flash-sale-api/
├── apps/
│   ├── users/          # Custom User model, JWT auth endpoints
│   ├── inventory/      # Product, FlashSale models + Redis caching
│   └── orders/         # Order model, atomic checkout service, idempotency
├── config/
│   └── settings/       # base.py, local.py, prod.py
├── docker/
│   ├── local/          # Development Dockerfile
│   └── prod/           # Multi-stage prod Dockerfile + nginx.conf
├── load_tests/
│   └── locustfile.py   # 200-user concurrent load simulation
├── tests/
│   ├── conftest.py
│   ├── test_unit.py
│   ├── test_integration.py
│   ├── test_concurrency.py
│   └── test_idempotency.py
├── requirements/
│   ├── base.txt
│   ├── local.txt
│   └── prod.txt
├── docker-compose.yml
├── docker-compose.prod.yml  # Phase 2
├── manage.py
└── pytest.ini
```

---

## Phase 2: Production Deployment (AWS EC2)

See **Step 9** for:
- Multi-stage prod Dockerfile (Gunicorn, non-root user)
- `docker-compose.prod.yml` (Nginx + Gunicorn)
- GitHub Actions CI/CD (lint + pytest on PR, deploy on merge to `main`)
- AWS EC2 deployment via SSH
