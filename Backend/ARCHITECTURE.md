# Flash Sale Inventory API — Architecture & Code Reference

---

## 1. High-Level Overview

This is a production-grade REST API built to handle hundreds of simultaneous users
trying to buy limited-stock items during a flash sale — without ever overselling.

```
Client (Browser / Mobile / Locust)
        │
        ▼
   [ Nginx ]          ← reverse proxy, serves static files (prod only)
        │
        ▼
   [ Gunicorn ]       ← WSGI server, 4 worker processes (prod only)
        │
        ▼
   [ Django + DRF ]   ← business logic, serializers, views
        │         │
        ▼         ▼
 [ PostgreSQL ] [ Redis ]
   primary DB    cache + rate limiting
```

> In local dev, Django's `runserver` is used directly (no Nginx/Gunicorn).

### What each service does

| Service | Role |
|---|---|
| Nginx | Terminates HTTP, serves `/static/`, proxies everything else to Gunicorn (prod only) |
| Gunicorn | Runs 4 sync Django workers, handles concurrent requests (prod only) |
| Django + DRF | Auth, inventory, orders — all business logic lives here |
| PostgreSQL 16 | Source of truth for all data, enforces DB-level constraints |
| Redis 7 | Caches product reads (60s TTL), stores rate-limit counters |

---

## 2. Project Directory Structure

```
flash-sale-api/
├── config/                   Django project config
│   ├── settings/
│   │   ├── base.py           shared settings (DB, Redis, DRF, JWT)
│   │   ├── local.py          DEBUG=True, loose hosts
│   │   └── prod.py           DEBUG=False, HTTPS headers
│   ├── urls.py               root URL routing
│   └── wsgi.py               WSGI entrypoint
│
├── apps/
│   ├── users/                custom User model + JWT auth
│   │   ├── models.py
│   │   ├── serializers.py
│   │   ├── views.py
│   │   ├── urls.py
│   │   ├── health.py         GET /api/v1/health/
│   │   └── management/
│   │       └── commands/
│   │           └── seed_data.py
│   │
│   ├── inventory/            Product + FlashSale
│   │   ├── models.py
│   │   ├── serializers.py
│   │   ├── views.py
│   │   ├── urls.py
│   │   └── flash_sale_urls.py
│   │
│   └── orders/               Order + checkout service
│       ├── models.py
│       ├── services.py       ← core concurrency logic lives here
│       ├── serializers.py
│       ├── views.py
│       ├── urls.py
│       └── throttles.py
│
├── tests/
│   ├── conftest.py
│   ├── test_unit.py
│   ├── test_integration.py
│   ├── test_concurrency.py
│   └── test_idempotency.py
│
├── load_tests/
│   └── locustfile.py
│
├── docker/
│   ├── local/Dockerfile
│   └── prod/Dockerfile + nginx.conf
│
├── requirements.txt          all dependencies (core + prod + testing)
├── docker-compose.yml        local dev stack
├── docker-compose.prod.yml   production stack
├── .env                      environment variables
├── pytest.ini
└── ruff.toml
```

---

## 3. Database Schema

### 3.1 users_user

Extends Django's AbstractUser. UUID primary key, email unique.

```
┌─────────────────────────────────────────────────────┐
│ users_user                                          │
├──────────────────┬──────────────────────────────────┤
│ id               │ UUID (PK, default=uuid4)          │
│ username         │ VARCHAR(150) UNIQUE               │
│ email            │ VARCHAR(254) UNIQUE               │
│ password         │ VARCHAR(128) hashed               │
│ is_staff         │ BOOLEAN                           │
│ is_active        │ BOOLEAN                           │
│ date_joined      │ TIMESTAMPTZ                       │
└──────────────────┴──────────────────────────────────┘
```

### 3.2 inventory_product

```
┌─────────────────────────────────────────────────────┐
│ inventory_product                                   │
├──────────────────┬──────────────────────────────────┤
│ id               │ UUID (PK)                         │
│ name             │ VARCHAR(255)                      │
│ sku              │ VARCHAR(64) UNIQUE INDEX          │
│ description      │ TEXT                              │
│ price            │ DECIMAL(10,2)                     │
│ stock_quantity   │ POSITIVE INT  ← CHECK >= 0        │
│ is_active        │ BOOLEAN                           │
│ created_at       │ TIMESTAMPTZ                       │
│ updated_at       │ TIMESTAMPTZ                       │
└──────────────────┴──────────────────────────────────┘
DB Constraint: stock_non_negative CHECK (stock_quantity >= 0)
```

### 3.3 inventory_flashsale

```
┌─────────────────────────────────────────────────────┐
│ inventory_flashsale                                 │
├──────────────────┬──────────────────────────────────┤
│ id               │ UUID (PK)                         │
│ product_id       │ UUID (FK → inventory_product)     │
│ sale_price       │ DECIMAL(10,2)                     │
│ start_time       │ TIMESTAMPTZ INDEX                 │
│ end_time         │ TIMESTAMPTZ INDEX                 │
│ max_quantity_per_user │ POSITIVE INT                 │
│ is_active        │ BOOLEAN                           │
└──────────────────┴──────────────────────────────────┘
```

### 3.4 orders_order

```
┌─────────────────────────────────────────────────────┐
│ orders_order                                        │
├──────────────────┬──────────────────────────────────┤
│ id               │ UUID (PK)                         │
│ user_id          │ UUID (FK → users_user PROTECT)    │
│ product_id       │ UUID (FK → inventory_product PROTECT) │
│ flash_sale_id    │ UUID (FK → flashsale SET_NULL, nullable) │
│ quantity         │ POSITIVE INT                      │
│ unit_price       │ DECIMAL(10,2)                     │
│ total_price      │ DECIMAL(10,2)                     │
│ status           │ VARCHAR(20) choices               │
│ idempotency_key  │ VARCHAR(128) UNIQUE INDEX         │
│ created_at       │ TIMESTAMPTZ                       │
└──────────────────┴──────────────────────────────────┘
Status choices: PENDING | CONFIRMED | FAILED | CANCELLED
Default status: CONFIRMED
```

### 3.5 Entity Relationship Diagram

```
users_user
    │
    │ 1─────────────────────────────────────── N
    │                                          │
    ▼                                          ▼
orders_order ──── N ──── inventory_product ──── N ──── inventory_flashsale
    │                           │
    └── flash_sale_id (nullable)┘
```

---

## 4. API Endpoints

### 4.1 Full Endpoint Map

| Method | URL | Auth | Throttle | Description |
|---|---|---|---|---|
| GET | /api/v1/health/ | Public | — | DB + Redis health check |
| POST | /api/v1/auth/register/ | Public | anon 30/min | Register new user |
| POST | /api/v1/auth/token/ | Public | anon 30/min | Get JWT tokens |
| POST | /api/v1/auth/token/refresh/ | Public | anon 30/min | Refresh access token |
| GET | /api/v1/products/ | Public | anon 30/min | List products (cached) |
| GET | /api/v1/products/{id}/ | Public | anon 30/min | Product detail (cached) |
| POST | /api/v1/products/ | Admin | user 60/min | Create product |
| POST | /api/v1/flash-sales/ | Admin | user 60/min | Schedule flash sale |
| POST | /api/v1/orders/checkout/ | User | checkout 10/min | Purchase item |
| GET | /api/v1/orders/ | User | user 60/min | My orders |
| GET | /swagger/ | Public | — | Swagger UI |
| GET | /redoc/ | Public | — | ReDoc |
| GET | /admin/ | Staff | — | Django admin |

### 4.2 Request / Response Schemas

#### POST /api/v1/auth/register/
```json
// Request
{ "username": "alice", "email": "alice@example.com", "password": "secret123" }

// Response 201
{ "id": "uuid", "username": "alice", "email": "alice@example.com" }
```

#### POST /api/v1/auth/token/
```json
// Request
{ "username": "alice", "password": "secret123" }

// Response 200
{ "access": "<jwt_access_token>", "refresh": "<jwt_refresh_token>" }
```

#### GET /api/v1/products/
```json
// Response 200
[
  {
    "id": "uuid",
    "name": "Wireless Headphones",
    "sku": "WH-001",
    "description": "",
    "price": "149.99",
    "stock_quantity": 500,
    "is_active": true,
    "created_at": "2024-01-01T00:00:00Z",
    "updated_at": "2024-01-01T00:00:00Z",
    "active_flash_sale": {
      "id": "uuid",
      "sale_price": "99.99",
      "start_time": "2024-01-01T00:00:00Z",
      "end_time": "2024-01-02T00:00:00Z",
      "max_quantity_per_user": 2,
      "is_active": true
    }
  }
]
```

#### POST /api/v1/orders/checkout/
```json
// Request Headers
Authorization: Bearer <access_token>
Idempotency-Key: 550e8400-e29b-41d4-a716-446655440000

// Request Body
{ "product_id": "uuid", "quantity": 1 }

// Response 201 — new order
{
  "id": "uuid",
  "product": "uuid",
  "flash_sale": "uuid or null",
  "quantity": 1,
  "unit_price": "99.99",
  "total_price": "99.99",
  "status": "CONFIRMED",
  "created_at": "2024-01-01T00:00:00Z"
}

// Response 200 — idempotent replay (same key sent again)
// same body as above, no stock deducted

// Response 409 — out of stock
{ "detail": "Insufficient stock." }

// Response 400 — missing idempotency key
{ "detail": "Idempotency-Key header is required." }

// Response 429 — rate limit exceeded
{ "detail": "Request was throttled." }
```

---

## 5. Authentication Flow

### How JWT works in this API

```
1. Client sends POST /api/v1/auth/token/
   { "username": "alice", "password": "alice" }

2. Django validates credentials against users_user table

3. simplejwt generates two tokens:
   - access token  → expires in 60 minutes
   - refresh token → expires in 7 days

4. Client stores tokens and sends access token on every protected request:
   Authorization: Bearer <access_token>

5. DRF JWTAuthentication middleware decodes the token,
   extracts user_id claim, fetches User from DB,
   attaches to request.user

6. When access token expires, client calls POST /api/v1/auth/token/refresh/
   { "refresh": "<refresh_token>" }
   → gets a new access token without re-entering password
```

### Token Structure (JWT Payload)

```json
{
  "token_type": "access",
  "exp": 1700000000,
  "iat": 1699996400,
  "jti": "unique-token-id",
  "user_id": "uuid-of-user"
}
```

### Settings

```python
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME":  timedelta(minutes=60),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "AUTH_HEADER_TYPES":      ("Bearer",),
    "USER_ID_FIELD":          "id",
    "USER_ID_CLAIM":          "user_id",
}
```

---

## 6. Core Concurrency Logic — Checkout Service

This is the most critical part of the entire codebase.
File: `apps/orders/services.py`

### The Problem
200 users hit `POST /checkout/` at the same time for a product with stock=5.
Without locking, all 200 read stock=5, all 200 pass the check, all 200 deduct — oversell.

### The Solution — select_for_update()

```
Request A                          Request B
────────                           ────────
BEGIN TRANSACTION                  BEGIN TRANSACTION
SELECT ... FOR UPDATE              SELECT ... FOR UPDATE ← BLOCKED, waits
  (acquires row lock)
stock=5, quantity=1 → OK
stock = 5-1 = 4
UPDATE product SET stock=4
INSERT INTO orders_order ...
COMMIT  (releases lock)
                                   ← UNBLOCKED, now reads stock=4
                                   stock=4, quantity=1 → OK
                                   stock = 4-1 = 3
                                   UPDATE product SET stock=3
                                   INSERT INTO orders_order ...
                                   COMMIT
```

### Full Checkout Flow (Step by Step)

```
POST /api/v1/orders/checkout/
        │
        ▼
1. CheckoutRateThrottle
   └─ 10 requests/min per user (Redis counter)
   └─ 429 if exceeded

        │
        ▼
2. JWTAuthentication
   └─ decode Bearer token
   └─ attach request.user
   └─ 401 if invalid/missing

        │
        ▼
3. Validate Idempotency-Key header
   └─ 400 if missing

        │
        ▼
4. CheckoutSerializer.is_valid()
   └─ product_id: UUID
   └─ quantity: int >= 1
   └─ 400 if invalid

        │
        ▼
5. services.checkout() called
        │
        ├─ 5a. Idempotency pre-check (outside transaction)
        │      SELECT * FROM orders_order
        │      WHERE idempotency_key=key AND user=user
        │      └─ if found → return existing order, created=False → 200 OK
        │
        ├─ 5b. BEGIN TRANSACTION
        │
        ├─ 5c. SELECT * FROM inventory_product
        │      WHERE id=product_id AND is_active=True
        │      FOR UPDATE          ← row lock acquired
        │      └─ 400 if not found
        │
        ├─ 5d. Find active FlashSale
        │      SELECT * FROM inventory_flashsale
        │      WHERE product=product
        │        AND is_active=True
        │        AND start_time <= now <= end_time
        │
        ├─ 5e. Flash sale quantity limit check
        │      └─ 400 if quantity > max_quantity_per_user
        │      └─ 400 if user already bought up to limit
        │
        ├─ 5f. Stock check
        │      └─ 409 if stock_quantity < quantity
        │
        ├─ 5g. Deduct stock
        │      product.stock_quantity -= quantity
        │      product.save(update_fields=["stock_quantity", "updated_at"])
        │
        ├─ 5h. Invalidate Redis cache
        │      cache.delete("product_list")
        │      cache.delete("product_{id}")
        │
        ├─ 5i. INSERT INTO orders_order
        │      └─ IntegrityError (duplicate key race) → fetch existing → 200
        │
        └─ 5j. COMMIT  ← lock released
                │
                ▼
        return order, created=True → 201 Created
```

---

## 7. Redis Caching Strategy

### What is cached

| Cache Key | Value | TTL | Invalidated when |
|---|---|---|---|
| `product_list` | Full serialized product list | 60s | Product created, stock changes, flash sale created |
| `product_{uuid}` | Single product with flash sale | 60s | That product's stock changes, its flash sale changes |

### Cache flow for GET /api/v1/products/

```
Request
   │
   ▼
cache.get("product_list")
   │
   ├─ HIT  → return cached JSON immediately (< 5ms)
   │
   └─ MISS → query PostgreSQL
              serialize with ProductSerializer
              cache.set("product_list", data, timeout=60)
              return data
```

### Cache invalidation on checkout

```python
product.stock_quantity -= quantity
product.save()
cache.delete("product_list")
cache.delete(f"product_{product.id}")
```

---

## 8. Rate Limiting

Backed by Redis — counters stored as Redis keys with TTL.

| Throttle Class | Scope | Limit | Applied to |
|---|---|---|---|
| AnonRateThrottle | anon | 30/min | All public endpoints |
| UserRateThrottle | user | 60/min | All authenticated endpoints |
| CheckoutRateThrottle | checkout | 10/min | POST /orders/checkout/ only |

### How it works internally

```
Request hits checkout endpoint
   │
   ▼
CheckoutRateThrottle.allow_request()
   │
   ▼
Redis key: throttle_checkout_<user_id>
   │
   ├─ count < 10 → increment counter, allow request
   └─ count >= 10 → return 429 Too Many Requests
                    Retry-After header set automatically
```

---

## 9. Settings Architecture

Three-layer split settings pattern:

```
config/settings/
├── base.py    ← everything shared: DB, Redis, DRF, JWT, apps, middleware
├── local.py   ← imports base, sets DEBUG=True, loose ALLOWED_HOSTS
└── prod.py    ← imports base, sets DEBUG=False, HTTPS security headers
```

Controlled by `DJANGO_SETTINGS_MODULE` env var:
- Local Docker: `config.settings.local`
- Production:   `config.settings.prod`

---

## 10. Docker Architecture

### Local (docker-compose.yml)

```
┌─────────────────────────────────────────────┐
│ Docker Network                              │
│                                             │
│  ┌──────────┐    ┌──────────┐  ┌─────────┐ │
│  │   web    │    │    db    │  │  redis  │ │
│  │ Django   │───▶│ Postgres │  │ Redis 7 │ │
│  │ :8000    │    │ :5432    │  │ :6379   │ │
│  └──────────┘    └──────────┘  └─────────┘ │
│       ▲                                     │
└───────┼─────────────────────────────────────┘
        │
   localhost:8000
```

> Local dev uses `python manage.py runserver` — no Nginx or Gunicorn.
> Locust is available as an optional service via `--profile load-test`.

### Production (docker-compose.prod.yml)

```
┌─────────────────────────────────────────────────────┐
│ Docker Network                                      │
│                                                     │
│  ┌─────────┐    ┌──────────┐    ┌──────────────┐   │
│  │  nginx  │───▶│   web    │    │      db      │   │
│  │  :80    │    │ Gunicorn │───▶│  Postgres 16 │   │
│  └─────────┘    │ :8000    │    └──────────────┘   │
│       ▲         └──────────┘                        │
│       │               │         ┌──────────────┐   │
└───────┼───────────────┼─────────│    redis     │   │
        │               └────────▶│   Redis 7    │   │
   EC2 :80                        └──────────────┘   │
```

### Prod Dockerfile — multi-stage build

```dockerfile
Stage 1 (builder):
  python:3.11-slim
  install build-essential + libpq-dev
  pip install -r requirements.txt

Stage 2 (runtime):
  python:3.11-slim  ← fresh image, no build tools
  copy site-packages from builder
  adduser app (non-root)
  collectstatic
  HEALTHCHECK curl /api/v1/health/
  CMD gunicorn --workers 4
```

---

## 11. Testing Strategy

### Test file breakdown

```
tests/
├── conftest.py
│   └── fixtures: api_client, user, admin_user, auth_client,
│                 admin_client, product, flash_sale, idempotency_key
│   └── helpers:  make_user(), make_product(), make_flash_sale()
│
├── test_unit.py          (10 tests)
│   ├── Product SKU uniqueness
│   ├── stock_non_negative DB constraint
│   ├── FlashSale time window filtering
│   ├── FlashSaleCreateSerializer end < start rejection
│   ├── Order idempotency_key uniqueness
│   └── Order default status = CONFIRMED
│
├── test_integration.py   (15 tests)
│   ├── Register → token → refresh full flow
│   ├── Product list/detail public access
│   ├── Redis cache hit on second request
│   ├── Cache invalidation on product create
│   ├── Checkout success, stock deduction
│   ├── Checkout 409 on out of stock
│   ├── Flash sale price used on checkout
│   ├── Cache invalidation on checkout
│   └── Order list isolated per user
│
├── test_concurrency.py   (1 test)
│   └── 20 threads × stock=5
│       assert successes == 5
│       assert failures  == 15
│       assert stock     == 0
│
└── test_idempotency.py   (2 tests)
    ├── Same key × 5 threads → 1 order, stock -1 once
    └── Different keys × 3 threads → 3 orders, stock -3
```

### Run commands

```bash
# All tests
docker compose run --rm web pytest

# Specific file
docker compose run --rm web pytest tests/test_concurrency.py -v

# With coverage
docker compose run --rm web pytest --cov=apps --cov-report=term-missing
```

---

## 12. CI/CD Pipeline

### ci.yml — runs on push to `main` / `develop` and PRs to `main`

```
Push / PR
   │
   ▼
GitHub Actions runner (ubuntu-latest)
   │
   ├─ Start Postgres 16 service container
   ├─ Start Redis 7 service container
   ├─ pip install -r requirements.txt
   ├─ ruff check .          ← lint, fails fast
   ├─ manage.py migrate
   └─ pytest --tb=short -q  ← full test suite
```

### deploy.yml — runs on push to `main`

```
Push to main
   │
   ▼
appleboy/ssh-action → EC2
   │
   ├─ git pull origin main
   ├─ docker compose -f docker-compose.prod.yml build --no-cache web
   ├─ docker compose -f docker-compose.prod.yml run --rm web manage.py migrate
   ├─ docker compose -f docker-compose.prod.yml up -d --remove-orphans
   └─ curl http://localhost/api/v1/health/  ← verify deploy succeeded
```

### Required GitHub Secrets

| Secret | Value |
|---|---|
| EC2_HOST | EC2 public IP or domain |
| EC2_USER | ubuntu |
| EC2_SSH_KEY | Contents of .pem private key |

---

## 13. Seed Data

Run once after migrations to populate sample data:

```bash
docker compose run --rm web python manage.py seed_data
```

Creates:
- 10 users (username == password for easy testing)
- 10 products across different categories
- 2 flash sales (1 active now, 1 upcoming)
- 100 orders distributed randomly across users and products

### User credentials

| Username | Password | Role |
|---|---|---|
| alice | alice | Regular user |
| bob | bob | Regular user |
| charlie | charlie | Regular user |
| diana | diana | Regular user |
| evan | evan | Regular user |
| fiona | fiona | Regular user |
| george | george | Regular user |
| hannah | hannah | Regular user |
| ivan | ivan | Regular user |
| julia | julia | Regular user |
| admin | (set via createsuperuser) | Staff / Admin |

---

## 14. Local Development Quick Reference

```bash
# Start everything
docker compose up --build

# Run migrations
docker compose run --rm web python manage.py migrate

# Create admin
docker compose run --rm web python manage.py createsuperuser

# Seed sample data
docker compose run --rm web python manage.py seed_data

# Run tests
docker compose run --rm web pytest

# Open Django shell
docker compose run --rm web python manage.py shell

# View logs
docker compose logs -f web

# Stop everything
docker compose down

# Stop + wipe DB volume
docker compose down -v
```

### URLs

| URL | Description |
|---|---|
| http://localhost:8000/swagger/ | Swagger UI |
| http://localhost:8000/redoc/ | ReDoc |
| http://localhost:8000/admin/ | Django admin |
| http://localhost:8000/api/v1/health/ | Health check |
| http://localhost:8089 | Locust UI (load-test profile) |
