# Project 1 (Frontend): High-Concurrency Flash Sale & Inventory UI (React JS)

> **Document Purpose:** This specification is designed for human developers and AI coding agents (Cursor, Copilot, Windsurf) to build the Frontend (FE) for **Project 1 (`flash-sale-api`)** using **plain React JS (JavaScript only — NO TypeScript)**. It visually showcases backend concurrency, idempotency, caching, and rate-limiting in action.

---

## 1. Frontend Overview & Goals
While the Django/DRF backend handles row-level locking and idempotency, the frontend makes those engineering feats **visible** to recruiters and users.

**Objective:** Build a fast, responsive Single Page Application (SPA) using **React JS (Vite) and Tailwind CSS** that connects to the Django/DRF Flash Sale API, displays live flash-sale countdown timers, manages JWT authentication with silent token refresh, and includes an interactive **"Idempotency & Concurrency Demo Bar"** so reviewers can test duplicate checkouts and out-of-stock states directly from the UI.

---

## 2. Tech Stack
* **Framework:** React 18+ with Vite (`react` template — **JavaScript only**)
* **Styling:** Tailwind CSS + `lucide-react` (Icons)
* **Routing:** `react-router-dom` (v6)
* **Server State & Caching:** `@tanstack/react-query` (React Query)
* **HTTP Client:** `axios` (with JWT & Refresh Token interceptors)
* **Notifications:** `sonner` (or `react-hot-toast`) for crisp status/error toasts
* **Containerization:** Docker (Vite dev server locally; Nginx static build in Phase 2)

---

## 3. Recommended Directory Structure
Place this in a `frontend/` folder inside the same monorepo (or as a sibling repo):
```text
frontend/
├── public/
├── src/
│   ├── api/
│   │   ├── client.js              # Axios instance + JWT refresh interceptor
│   │   ├── auth.js                # Register, Login, Refresh calls
│   │   ├── products.js            # Fetch products, create product, create flash sale
│   │   └── orders.js              # Checkout (with Idempotency-Key) & list orders
│   ├── components/
│   │   ├── Navbar.jsx             # Nav links, user badge, Admin toggle, Logout
│   │   ├── ProductCard.jsx        # Price, Sale Price, Stock badge, Countdown timer
│   │   ├── CheckoutModal.jsx      # Quantity selector, Idempotency-Key display, Buy button
│   │   ├── CountdownTimer.jsx     # Live HH:MM:SS flash sale timer
│   │   └── ProtectedRoute.jsx     # Auth guard wrapper
│   ├── context/
│   │   └── AuthContext.jsx        # User state, login/logout helpers
│   ├── pages/
│   │   ├── HomePage.jsx           # Active Flash Sales & Product Catalog
│   │   ├── LoginPage.jsx
│   │   ├── RegisterPage.jsx
│   │   ├── OrdersPage.jsx         # User's order history
│   │   └── AdminPage.jsx          # Create Products & Schedule Flash Sales
│   ├── App.jsx
│   ├── main.jsx
│   └── index.css
├── docker/
│   ├── local/
│   │   └── Dockerfile             # Node 20 Alpine running Vite dev server
│   └── prod/
│       ├── Dockerfile             # Multi-stage: Node build -> Nginx serve
│       └── nginx.conf             # SPA fallback (try_files $uri /index.html)
├── .env.example
├── package.json
├── tailwind.config.js
└── vite.config.js
```

---

## 4. Phase 1: Local Dockerization & Backend Integration

### Docker Compose Integration (`docker-compose.yml`)
Add the `frontend` service to your existing `docker-compose.yml`:
* **Service Name:** `frontend`
* **Port Mapping:** `5173:5173`
* **Command:** `npm run dev -- --host 0.0.0.0`
* **Environment Variables (`.env.example`):**
  ```env
  VITE_API_BASE_URL=http://localhost:8000/api/v1
  ```

### Backend CORS Requirement (Django)
Ensure `django-cors-headers` is installed in the Django backend with:
* `CORS_ALLOWED_ORIGINS = ["http://localhost:5173"]`
* `CORS_ALLOW_HEADERS` must explicitly allow `"idempotency-key"` alongside default headers (`authorization`, `content-type`).

---

## 5. Pages & Core UI Features

### 5.1 Authentication (`/login`, `/register`)
* Clean centered card forms with client-side validation.
* On login, store `access` and `refresh` tokens in `localStorage` and redirect to `/`.
* **Axios Interceptor (`src/api/client.js`):**
  * Automatically attaches `Authorization: Bearer <access_token>` to all requests.
  * On `401 Unauthorized`, automatically calls `POST /api/v1/auth/token/refresh/`, updates the token, and retries the failed request seamlessly.

### 5.2 Live Flash Sale Storefront (`/`)
* **Hero Banner:** Highlights the active flash sale with a live `CountdownTimer`.
* **Product Grid:** Displays `ProductCard` items fetched via React Query (`GET /api/v1/products/`).
  * Shows original price (strikethrough) vs. `sale_price` when a flash sale is active.
  * **Live Stock Indicator:** Color-coded badge (`In Stock: 5` in green/amber, `Sold Out` in red).
  * **Auto-Refresh:** Poll product stock every 10 seconds (or provide a "Refresh Stock" button) so users see live inventory drops.

### 5.3 Checkout Modal & Idempotency Showcase
When a user clicks **"Buy Now"** on a product:
1. Generate a fresh UUID v4 (`crypto.randomUUID()`) as the `idempotencyKey` for this checkout attempt.
2. Allow selecting `quantity` (capped by `max_quantity_per_user` if on flash sale).
3. **Portfolio Demo Feature ("Test Idempotency" Button):**
   * Display the generated `Idempotency-Key` in a small monospace badge inside the modal.
   * Include a secondary button: **"Simulate Double-Click (Send 2x)"** which fires two identical `POST /api/v1/orders/checkout/` requests simultaneously (`Promise.all`) with the *same* `Idempotency-Key` and displays both HTTP responses (`201 Created` and `200 OK - Idempotent Replay`) in a toast/alert.
4. **Error Handling UX:**
   * `201 Created` → Green toast: *"Order confirmed!"* + invalidate product & orders queries.
   * `200 OK` → Blue toast: *"Duplicate request detected — returned existing order (No double charge)."*
   * `409 Conflict` → Red toast: *"Sold out! Another buyer grabbed the last item."* + refresh product stock.
   * `429 Too Many Requests` → Amber toast: *"Too many checkout attempts. Please wait a moment."*

### 5.4 My Orders (`/orders`)
* Protected route displaying a clean table/card list of `GET /api/v1/orders/`.
* Columns: Order ID (truncated UUID), Product Name, Quantity, Unit Price, Total Price, Status badge (`CONFIRMED`, `FAILED`), Idempotency Key, and Timestamp.

### 5.5 Admin Panel (`/admin`)
* Simple tabbed interface for Admin users to:
  1. **Create Product** (`POST /api/v1/products/`): Name, SKU, Price, Stock Quantity.
  2. **Schedule Flash Sale** (`POST /api/v1/flash-sales/`): Select Product, Sale Price, Start Time, End Time, Max Qty/User.

---

## 6. Expected Backend JSON Shapes (Reference for AI Agent)

### Product Object
```json
{
  "id": "uuid",
  "name": "Mechanical Keyboard",
  "sku": "KB-001",
  "description": "Wireless 75% keyboard",
  "price": "120.00",
  "stock_quantity": 5,
  "is_active": true,
  "active_flash_sale": {
    "id": "uuid",
    "sale_price": "79.99",
    "start_time": "2026-01-01T10:00:00Z",
    "end_time": "2026-01-01T12:00:00Z",
    "max_quantity_per_user": 1
  }
}
```

### Order Object
```json
{
  "id": "uuid",
  "product": "uuid",
  "product_name": "Mechanical Keyboard",
  "quantity": 1,
  "unit_price": "79.99",
  "total_price": "79.99",
  "status": "CONFIRMED",
  "idempotency_key": "550e8400-e29b-41d4-a716-446655440000",
  "created_at": "2026-01-01T10:05:00Z"
}
```

---

## 7. Phase 2: Production & Deployment Plan (Post-Local)
1. **Multi-Stage Production Dockerfile:** Build static assets (`npm run build`) with Node 20, then copy `dist/` into `nginx:alpine`.
2. **Unified Nginx Reverse Proxy on AWS EC2:** Serve the React SPA at `/` and proxy `/api/*` and `/api/docs/` directly to the Django Gunicorn container (eliminating CORS issues in production).

---

## 8. Step-by-Step Build Checklist (For AI Agent / Daily Commits)
- [ ] **Step 1:** Initialize Vite + React JS (JavaScript) + Tailwind CSS project in `frontend/` and add local `Dockerfile` + `docker-compose.yml` service.
- [ ] **Step 2:** Set up `src/api/client.js` (Axios + JWT/Refresh interceptors) and `AuthContext.jsx`.
- [ ] **Step 3:** Build `LoginPage.jsx`, `RegisterPage.jsx`, `Navbar.jsx`, and `ProtectedRoute.jsx`.
- [ ] **Step 4:** Build `HomePage.jsx`, `ProductCard.jsx`, and `CountdownTimer.jsx` wired to `GET /api/v1/products/`.
- [ ] **Step 5:** Build `CheckoutModal.jsx` with `Idempotency-Key` header generation, `Simulate Double-Click` demo button, and `201`/`200`/`409`/`429` toast handling.
- [ ] **Step 6:** Build `OrdersPage.jsx` and `AdminPage.jsx` (Create Product + Schedule Flash Sale).
- [ ] **Step 7 (Phase 2):** Add production multi-stage `Dockerfile` + `nginx.conf` and integrate with AWS EC2 deployment.