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

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and [Docker Compose](https://docs.docker.com/compose/install/) installed

---

## Quick Start (Local Dev)

```bash
# 1. Clone the repo and enter the backend directory
git clone <repo-url>
cd flash-sale-api

# 2. Copy the environment file
cp .env.example .env

# 3. Build and start all services (web + db + redis)
docker compose up --build

# 4. In a separate terminal, run migrations
docker compose run --rm web python manage.py migrate

# 5. (Optional) Seed sample data
docker compose run --rm web python manage.py seed_data
```

| URL | Description |
|---|---|
| `http://localhost:8000/api/v1/health/` | Health check (DB + Redis) |
| `http://localhost:8000/swagger/` | Swagger UI |
| `http://localhost:8000/redoc/` | ReDoc |
| `http://localhost:8000/admin/` | Django admin |

---

## Admin Access

**1. Create a superuser**
```bash
docker compose run --rm web python manage.py createsuperuser
```

You will be prompted to enter:
```
Username: admin
Email: admin@example.com
Password: <your-password>
Password (again): <your-password>
```

**2. Log in to Django Admin**

Go to `http://localhost:8000/admin/` and use the username and password you just set.

> The superuser can create products and schedule flash sales via the admin panel or the API endpoints that require Admin auth.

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
├── requirements.txt        # All dependencies (core + prod + testing)
├── docker-compose.yml
├── docker-compose.prod.yml
├── manage.py
└── pytest.ini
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

## Production Deployment

```bash
# 1. Copy and configure the prod env file
cp .env.prod.example .env

# 2. Build and start the production stack (Nginx + Gunicorn)
docker compose -f docker-compose.prod.yml up --build -d

# 3. Run migrations
docker compose -f docker-compose.prod.yml run --rm web python manage.py migrate
```

| URL | Description |
|---|---|
| `http://<host>/api/v1/health/` | Health check |
| `http://<host>/swagger/` | Swagger UI |
| `http://<host>/admin/` | Django admin |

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

---

## Common Commands

```bash
# Start all services
docker compose up --build

# Run migrations
docker compose run --rm web python manage.py migrate

# Create superuser
docker compose run --rm web python manage.py createsuperuser

# Seed sample data
docker compose run --rm web python manage.py seed_data

# Open Django shell
docker compose run --rm web python manage.py shell

# View logs
docker compose logs -f web

# Stop all services
docker compose down

# Stop and wipe DB volume
docker compose down -v
```
