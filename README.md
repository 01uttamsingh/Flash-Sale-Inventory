# Flash Sale Inventory

A full-stack high-concurrency flash sale platform with a **zero overselling guarantee**.

| Layer | Technology |
|---|---|
| Backend | Django 5 + DRF + PostgreSQL 16 + Redis 7 |
| Frontend | React 18 + Vite + Tailwind CSS |
| Auth | JWT (access + refresh tokens) |
| Containerisation | Docker + Docker Compose |

---

## Project Structure

```
Flash-Sale-Inventory/
├── Backend/                  # Django REST API
│   ├── apps/
│   │   ├── users/            # Auth, custom User model
│   │   ├── inventory/        # Product, FlashSale + Redis caching
│   │   └── orders/           # Checkout service, idempotency
│   ├── config/settings/      # base.py, local.py, prod.py
│   ├── tests/                # Unit, integration, concurrency, idempotency
│   ├── load_tests/           # Locust 200-user simulation
│   ├── .env                  # ← you create this (copy from .env.example)
│   ├── .env.example
│   └── requirements.txt
├── Frontend/
│   └── frontend/             # React + Vite SPA
│       ├── src/
│       │   ├── api/          # axios client, auth, products, orders
│       │   ├── components/   # Navbar, ProductCard, CheckoutModal, etc.
│       │   ├── context/      # AuthContext
│       │   └── pages/        # Home, Login, Register, Orders, Admin
│       └── .env              # ← you create this (copy from .env.example)
├── docker/
│   ├── backend/
│   │   └── local/Dockerfile
│   └── frontend/
│       └── local/Dockerfile
├── docker-compose.yml        # Local dev stack (all services)
└── PRODUCTION.md             # Production deployment guide
```

---

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and [Docker Compose](https://docs.docker.com/compose/install/)
- Git

---

## Local Development Setup

All commands are run from this root directory (`Flash-Sale-Inventory/`).

### 1. Clone the repo

```bash
git clone <repo-url>
cd Flash-Sale-Inventory
```

### 2. Set up environment variables

```bash
cp Backend/.env.example Backend/.env
cp Frontend/frontend/.env.example Frontend/frontend/.env
```

Edit `Backend/.env` with your values (defaults work out of the box for local dev):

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

# Optional feature flags
ENABLE_SLOT_RESERVATIONS=False
SLOT_RESERVATION_TTL_SECONDS=120
```

`Frontend/frontend/.env` only needs:

```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

### 3. Build and start all services

```bash
docker compose up --build
```

This starts: `web` (Django), `frontend` (Vite), `db` (PostgreSQL), `redis`.

### 4. Run database migrations

Open a second terminal:

```bash
docker compose run --rm web python manage.py migrate
```

### 5. Create a superuser (Admin access)

```bash
docker compose run --rm web python manage.py createsuperuser
```

You will be prompted:

```
Username: admin
Email: admin@example.com
Password: <your-password>
Password (again): <your-password>
```

### 6. (Optional) Seed sample data

```bash
docker compose run --rm web python manage.py seed_data
```

Creates 10 users, 10 products, 2 flash sales, and 100 sample orders.

| Seeded Username | Password | Role |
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

## Access the App

After running `docker compose up --build` and migrations, open these in your browser:

### Frontend

| URL | Description |
|---|---|
| http://localhost:5173 | React app — browse products, flash sales, checkout |
| http://localhost:5173/login | Login page |
| http://localhost:5173/register | Register page |
| http://localhost:5173/orders | Order history + slide-over inspector & cancellation (login required) |
| http://localhost:5173/profile | User profile (login required) |
| http://localhost:5173/benchmarks | Locust load-test benchmarks dashboard |
| http://localhost:5173/admin | Admin panel — create products, schedule/duplicate flash sales, restock +10 (staff only) |

### Backend

| URL | Description |
|---|---|
| http://localhost:8000/api/v1/health/ | Health check — confirms DB + Redis are up |
| http://localhost:8000/api/v1/events/stream/ | SSE live event stream (`stock_updated`, `flash_sale_changed`, `order_cancelled`) with DB polling fallback |
| http://localhost:8000/api/v1/benchmarks/ | Serves `Backend/load_tests/latest_benchmark.json` |
| http://localhost:8000/api/v1/orders/{id}/cancel/ | `POST` — cancels eligible order, atomically restocks product, invalidates cache |
| http://localhost:8000/api/v1/products/{id}/ | `GET` (cached) / `PATCH` (admin-only atomic `stock_quantity_delta` restock) |
| http://localhost:8000/swagger/ | Swagger UI — interactive API docs |
| http://localhost:8000/redoc/ | ReDoc — readable API docs |
| http://localhost:8000/admin/ | Django admin panel |

### Load Testing (optional)

| URL | Description |
|---|---|
| http://localhost:8089 | Locust UI — run after `docker compose --profile load-test up locust` |

---

## Frontend Features

- Live flash sale countdown timers (both active "Ends in" and upcoming "Starts in" pre-sale states)
- Product grid with `tabular-nums` prices/timers/quotas, low-stock, sold-out, and per-user claimed allowance (`Claimed: X/max`)
- SSE live updates (`/api/v1/events/stream/`) with automatic polling fallback
- Contention telemetry strip with live `201`/`200`/`409`/`429` counters and stock-velocity sparkline
- JWT auth with silent token refresh and centered error modal dialogs
- Checkout modal with toggleable `Idempotency-Key` details, request states (`Idle`, `Sending`, `Retrying`, `Locked`, `Done`), and per-attempt latency
- **"Simulate Double-Click (Send 2×)"** — fires 2 identical checkout requests simultaneously
- **War-Room Mode** — fires 2–50 parallel attempts with unique keys, showing an outcome matrix and `429` retry countdown
- Orders inspector slide-over drawer with full UUIDs, `idempotency_key`, pricing breakdown, copyable `curl` replay, and **Cancel Order**
- Admin panel with overlap warnings, live discount preview, duplicate-sale action, and atomic **Restock (+10)**
- Load-test **Benchmarks** view (`/benchmarks`) reading `Backend/load_tests/latest_benchmark.json`

---

## Running Tests

```bash
# All tests
docker compose run --rm web pytest

# With coverage report
docker compose run --rm web pytest --cov=apps --cov-report=term-missing

# Concurrency + idempotency only
docker compose run --rm web pytest tests/test_concurrency.py tests/test_idempotency.py -v
```

---

## Load Testing (Locust)

```bash
# Start Locust UI
docker compose --profile load-test up locust
```

Open `http://localhost:8089`, set **200 users**, **20 spawn rate**, host `http://web:8000`.

### Exporting Benchmarks for `/benchmarks`
After running Locust, export stats JSON to `Backend/load_tests/latest_benchmark.json` with:
```json
{
  "generated_at": "2026-12-26T15:00:00Z",
  "summary": {
    "total_requests": 12450,
    "rps": 103.8,
    "median_ms": 42,
    "p95_ms": 148,
    "p99_ms": 230,
    "error_rate": 0.0,
    "oversell_count": 0
  },
  "stats": []
}
```
The frontend `/benchmarks` page reads this file via `GET /api/v1/benchmarks/`.

---

## Common Commands

```bash
# Start all services
docker compose up --build

# Start in background
docker compose up -d

# Run migrations
docker compose run --rm web python manage.py migrate

# Create superuser
docker compose run --rm web python manage.py createsuperuser

# Seed sample data
docker compose run --rm web python manage.py seed_data

# Open Django shell
docker compose run --rm web python manage.py shell

# View backend logs
docker compose logs -f web

# View frontend logs
docker compose logs -f frontend

# Stop all services
docker compose down

# Stop and wipe DB volume (full reset)
docker compose down -v

#Locust Test run the BE
docker compose --profile load-test up locust
```

---

## Production Deployment

See [PRODUCTION.md](./PRODUCTION.md) for the full production setup guide.

---

## Key Engineering Decisions

### Zero Overselling
Every checkout uses `transaction.atomic()` + `select_for_update()` to row-lock the product row. No two transactions can deduct stock simultaneously.

### Idempotency
Every `POST /checkout/` requires an `Idempotency-Key` UUID header. Duplicate requests return the existing order (`200 OK`) without touching stock.

### Redis Caching
Product list and detail endpoints are cached in Redis for 60 seconds. Cache is invalidated on every stock change, product create, or flash sale update.

### Rate Limiting
- Anonymous users: `30/minute`
- Authenticated users: `60/minute`
- Checkout endpoint: `10/minute` per user
- `429 Too Many Requests` returns structured JSON (`code`, `message`, `detail`, `retry_after`) and a `Retry-After` header

### Live Updates (SSE)
- `GET /api/v1/events/stream/` streams `stock_updated`, `flash_sale_changed`, and `order_cancelled` events via Redis pub/sub
- Falls back automatically to DB snapshot polling on the backend and periodic refetch on the frontend if pub/sub is unavailable

### Optional Soft Slot Reservations
- Controlled by `ENABLE_SLOT_RESERVATIONS` (default `False`) and `SLOT_RESERVATION_TTL_SECONDS` (default `120`)
- Stores TTL-bound reservation keys in Redis without changing direct `/checkout/` behavior when disabled
