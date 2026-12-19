# Project 1: High-Concurrency Flash Sale & Inventory API

> **Document Purpose:** This specification is designed as a single source of truth for both human developers and AI coding agents (e.g., Cursor, GitHub Copilot, Windsurf). Follow the architecture, schema, concurrency rules, and phased workflow strictly.

---

## 1. Project Overview & Problem Statement
During high-traffic flash sales, hundreds of users attempt to purchase the same limited-stock item simultaneously. Standard CRUD backends suffer from **race conditions (overselling)**, **duplicate charges (network retries)**, and **database bottlenecks**.

**Objective:** Build a production-grade REST API using **Django & Django REST Framework (DRF)** that guarantees zero overselling under high concurrency, enforces idempotent checkouts, caches read-heavy product data in **Redis**, and runs completely locally via **Docker Compose** before deploying to **AWS EC2**.

---

## 2. Tech Stack
* **Language:** Python 3.11+
* **Framework:** Django 5.x, Django REST Framework (DRF)
* **Authentication:** JWT (`djangorestframework-simplejwt`)
* **Database:** PostgreSQL 16 (Primary transactional store)
* **Cache & Rate Limiting:** Redis 7 (`django-redis`)
* **Containerization:** Docker & Docker Compose
* **Testing:** `pytest`, `pytest-django`, `factory-boy`
* **Load Testing:** `Locust`
* **API Documentation:** `drf-spectacular` (OpenAPI 3 / Swagger UI)
* **CI/CD & Production (Phase 2):** GitHub Actions, Gunicorn, Nginx, AWS EC2

---

## 3. Recommended Directory Structure
```text
flash-sale-api/
├── .github/
│   └── workflows/
│       └── ci.yml                 # Phase 2: Linting + Pytest
├── config/                        # Django project settings
│   ├── __init__.py
│   ├── settings/
│   │   ├── base.py
│   │   ├── local.py
│   │   └── prod.py
│   ├── urls.py
│   └── wsgi.py
├── apps/
│   ├── users/                     # Custom User model & JWT Auth
│   ├── inventory/                 # Products, FlashSales, Stock management
│   └── orders/                    # Checkout, Order, Idempotency logic
├── load_tests/
│   └── locustfile.py              # Concurrent checkout simulation
├── docker/
│   ├── local/
│   │   └── Dockerfile
│   └── prod/
│       ├── Dockerfile
│       └── nginx.conf
├── docker-compose.yml             # Local development stack
├── docker-compose.prod.yml        # Phase 2: Production stack
├── requirements/
│   ├── base.txt
│   ├── local.txt
│   └── prod.txt
├── .env.example
├── manage.py
├── pytest.ini
└── README.md
```

---

## 4. Phase 1: Local Development & Dockerization Setup

### Docker Compose Services (`docker-compose.yml`)
1. **`web`**: Django app running on `0.0.0.0:8000` with live code reload (bind mount).
2. **`db`**: `postgres:16-alpine` with persistent volume and healthcheck (`pg_isready`).
3. **`redis`**: `redis:7-alpine` with healthcheck (`redis-cli ping`).
4. **`locust`** *(optional profile)*: Runs `load_tests/locustfile.py` against `http://web:8000` to simulate concurrent users locally.

### Required Environment Variables (`.env.example`)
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

## 5. Database Schema & Models

### 5.1 `User` (`apps/users/models.py`)
* Extend `AbstractUser`.
* Use `email` as a unique field for login alongside `username`.

### 5.2 `Product` (`apps/inventory/models.py`)
* `id`: UUIDField (Primary Key, default=`uuid.uuid4`, editable=False)
* `name`: CharField(max_length=255)
* `sku`: CharField(max_length=64, unique=True, db_index=True)
* `description`: TextField(blank=True)
* `price`: DecimalField(max_digits=10, decimal_places=2)
* `stock_quantity`: PositiveIntegerField(default=0)
* `is_active`: BooleanField(default=True)
* `created_at`: DateTimeField(auto_now_add=True)
* `updated_at`: DateTimeField(auto_now=True)
* **DB Constraint:** `CheckConstraint(check=Q(stock_quantity__gte=0), name="stock_non_negative")`

### 5.3 `FlashSale` (`apps/inventory/models.py`)
* `id`: UUIDField (Primary Key)
* `product`: ForeignKey(`Product`, on_delete=CASCADE, related_name="flash_sales")
* `sale_price`: DecimalField(max_digits=10, decimal_places=2)
* `start_time`: DateTimeField(db_index=True)
* `end_time`: DateTimeField(db_index=True)
* `max_quantity_per_user`: PositiveIntegerField(default=1)
* `is_active`: BooleanField(default=True)

### 5.4 `Order` (`apps/orders/models.py`)
* `id`: UUIDField (Primary Key)
* `user`: ForeignKey(`User`, on_delete=PROTECT, related_name="orders")
* `product`: ForeignKey(`Product`, on_delete=PROTECT)
* `flash_sale`: ForeignKey(`FlashSale`, null=True, blank=True, on_delete=SET_NULL)
* `quantity`: PositiveIntegerField()
* `unit_price`: DecimalField(max_digits=10, decimal_places=2)
* `total_price`: DecimalField(max_digits=10, decimal_places=2)
* `status`: CharField(choices=[`PENDING`, `CONFIRMED`, `FAILED`, `CANCELLED`], default=`CONFIRMED`)
* `idempotency_key`: CharField(max_length=128, unique=True, db_index=True)
* `created_at`: DateTimeField(auto_now_add=True)

---

## 6. Core Backend Engineering Rules (CRITICAL)

### 6.1 Concurrency Control (Zero Overselling)
In the checkout service (`apps/orders/services.py`), **NEVER** read stock and update it in separate queries.
* Wrap the entire checkout operation in `with transaction.atomic():`.
* Lock the product row using `Product.objects.select_for_update().get(id=product_id)`.
* Validate `product.stock_quantity >= quantity`. If insufficient, raise a `409 Conflict` (`OutOfStockError`).
* Deduct stock and save inside the same atomic block.

### 6.2 Idempotency Keys
* Every `POST /api/v1/orders/checkout/` request **MUST** include an `Idempotency-Key` HTTP header (UUID string).
* Before locking/deducting stock, check if an `Order` with that `idempotency_key` (and `user`) already exists.
* If it exists, immediately return `200 OK` with the existing order payload without deducting stock again.
* Handle race conditions where two identical idempotency keys hit simultaneously by catching `IntegrityError` and returning the existing order.

### 6.3 Redis Caching
* Cache `GET /api/v1/products/` and `GET /api/v1/products/{id}/` in Redis (TTL: 60 seconds).
* **Cache Invalidation:** Invalidate the product's cache key whenever stock is updated or a flash sale starts/ends.

### 6.4 Rate Limiting
* Apply DRF throttling backed by Redis:
  * Anonymous users: `30/minute`
  * Authenticated checkout endpoint: `10/minute` per user to prevent bot scraping.

---

## 7. API Endpoints Specification

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register/` | Public | Register a new user |
| `POST` | `/api/v1/auth/token/` | Public | Obtain JWT access & refresh tokens |
| `POST` | `/api/v1/auth/token/refresh/` | Public | Refresh JWT access token |
| `GET` | `/api/v1/products/` | Public | List active products (Redis cached) |
| `GET` | `/api/v1/products/{id}/` | Public | Product details + active flash sale info |
| `POST` | `/api/v1/products/` | Admin | Create a product |
| `POST` | `/api/v1/flash-sales/` | Admin | Schedule a flash sale for a product |
| `POST` | `/api/v1/orders/checkout/` | User | Purchase item (Requires `Idempotency-Key` header) |
| `GET` | `/api/v1/orders/` | User | List authenticated user's orders |
| `GET` | `/api/v1/health/` | Public | Health check (verifies DB + Redis connectivity) |
| `GET` | `/api/docs/` | Public | Interactive Swagger UI (`drf-spectacular`) |

### Checkout Request Example
```http
POST /api/v1/orders/checkout/
Authorization: Bearer <access_token>
Idempotency-Key: 550e8400-e29b-41d4-a716-446655440000
Content-Type: application/json

{
  "product_id": "uuid-here",
  "quantity": 1
}
```

### Expected Status Codes
* `201 Created`: Order successfully placed.
* `200 OK`: Idempotent replay (order already processed).
* `400 Bad Request`: Missing `Idempotency-Key`, invalid quantity, or exceeds `max_quantity_per_user`.
* `409 Conflict`: Product is out of stock or flash sale has ended.
* `429 Too Many Requests`: Rate limit exceeded.

---

## 8. Testing & Load Testing Strategy

### 8.1 Automated Tests (`pytest`)
1. **Unit Tests:** Model constraints (negative stock rejected), serializer validation, flash sale time window logic.
2. **Integration Tests:** Full auth flow, checkout flow, cache hit/invalidation verification.
3. **Concurrency Test:** Use Python's `concurrent.futures.ThreadPoolExecutor` with 20 simultaneous threads trying to buy a product with `stock_quantity=5`. Assert that **exactly 5** succeed (`201`), **15** fail (`409`), and final `stock_quantity == 0`.
4. **Idempotency Test:** Send the same `Idempotency-Key` 5 times concurrently; assert only 1 order is created and stock is deducted only once.

### 8.2 Load Testing (`Locust`)
* Create `load_tests/locustfile.py` simulating 200 concurrent users hitting `/api/v1/products/` and `/api/v1/orders/checkout/`.
* Record metrics (Requests/sec, p95 latency, 0% oversell rate) to document in `README.md`.

---

## 9. Phase 2: Production & Deployment Plan (Post-Local)
Once local Docker tests and Locust benchmarks pass:
1. **Production Dockerfile:** Multi-stage build using non-root user and `gunicorn` WSGI server.
2. **Reverse Proxy:** Add `Nginx` container in `docker-compose.prod.yml` to serve static files and proxy traffic to Gunicorn.
3. **CI/CD (GitHub Actions):**
   * On PR/Push to `main`: Run `ruff` (linter/formatter) and `pytest` against ephemeral Postgres & Redis service containers.
   * On merge to `main`: SSH into **AWS EC2**, pull latest code, rebuild containers, run migrations, and restart services.

---

## 10. Step-by-Step Build Checklist (For AI Agent / Daily Commits)
- [ ] **Step 1:** Initialize repo, directory structure, `requirements/`, `.env.example`, and local `Dockerfile` + `docker-compose.yml`.
- [ ] **Step 2:** Configure split Django settings (`base.py`, `local.py`, `prod.py`), PostgreSQL, Redis, and `/api/v1/health/`.
- [ ] **Step 3:** Implement `apps/users` with custom User model and JWT endpoints.
- [ ] **Step 4:** Implement `apps/inventory` (`Product`, `FlashSale` models, serializers, views, and Redis caching).
- [ ] **Step 5:** Implement `apps/orders` (`Order` model, atomic `select_for_update()` checkout service, and `Idempotency-Key` logic).
- [ ] **Step 6:** Add `drf-spectacular` Swagger docs and Redis-backed rate limiting.
- [ ] **Step 7:** Write `pytest` suite including multi-threaded concurrency and idempotency tests.
- [ ] **Step 8:** Build and run `Locust` load test locally; document results in `README.md`.
- [ ] **Step 9 (Phase 2):** Add `docker-compose.prod.yml` (Gunicorn + Nginx), GitHub Actions CI/CD, and deploy to AWS EC2.