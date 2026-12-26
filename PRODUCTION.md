# Production Deployment Guide

This project currently runs locally via Docker Compose. This document covers everything needed to deploy it to a production server (e.g. AWS EC2).

---

## What You'll Need to Create

Production requires files that are intentionally not committed:

| File to create | Based on |
|---|---|
| `Backend/.env` | See env vars section below |
| `docker-compose.prod.yml` | See compose section below |
| `docker/backend/prod/Dockerfile` | See Dockerfile section below |
| `docker/backend/prod/nginx.conf` | See nginx section below |
| `docker/frontend/prod/Dockerfile` | See Dockerfile section below |
| `docker/frontend/prod/nginx.conf` | See nginx section below |
| `Backend/config/settings/prod.py` | See settings section below |

---

## 1. Backend Environment Variables (`Backend/.env`)

```env
DJANGO_SETTINGS_MODULE=config.settings.prod
SECRET_KEY=<replace-with-strong-random-secret>
DEBUG=False
ALLOWED_HOSTS=<your-domain-or-ec2-ip>

POSTGRES_DB=flashsale_db
POSTGRES_USER=flashsale_user
POSTGRES_PASSWORD=<replace-with-strong-password>
POSTGRES_HOST=db
POSTGRES_PORT=5432

REDIS_URL=redis://redis:6379/1

ENABLE_SLOT_RESERVATIONS=False
SLOT_RESERVATION_TTL_SECONDS=120
```

Generate a strong secret key:
```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

---

## 2. Frontend Environment Variables (`Frontend/frontend/.env`)

```env
VITE_API_BASE_URL=http://<your-domain-or-ip>/api/v1
```

---

## 3. Production Settings (`Backend/config/settings/prod.py`)

```python
from .base import *  # noqa

DEBUG = False

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

CORS_ALLOWED_ORIGINS = [
    "https://<your-domain>",
]

CORS_ALLOW_HEADERS = [
    "accept",
    "accept-encoding",
    "authorization",
    "content-type",
    "dnt",
    "origin",
    "user-agent",
    "x-csrftoken",
    "x-requested-with",
    "idempotency-key",
]
```

---

## 4. Backend Dockerfile (`docker/backend/prod/Dockerfile`)

```dockerfile
# Stage 1: build dependencies
FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Stage 2: lean runtime image
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod

RUN apt-get update && apt-get install -y --no-install-recommends libpq-dev curl \
    && rm -rf /var/lib/apt/lists/* \
    && addgroup --system app && adduser --system --ingroup app app

WORKDIR /app

COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY --chown=app:app . .

RUN python manage.py collectstatic --noinput

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD curl -f http://localhost:8000/api/v1/health/ || exit 1

CMD ["gunicorn", "config.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "4", \
     "--worker-class", "sync", \
     "--timeout", "60", \
     "--access-logfile", "-", \
     "--error-logfile", "-"]
```

---

## 5. Backend Nginx Config (`docker/backend/prod/nginx.conf`)

```nginx
upstream django {
    server web:8000;
}

server {
    listen 80;

    add_header X-Frame-Options           DENY;
    add_header X-Content-Type-Options    nosniff;
    add_header X-XSS-Protection          "1; mode=block";
    add_header Referrer-Policy           "strict-origin-when-cross-origin";

    location /static/ {
        alias /app/staticfiles/;
        expires 30d;
        add_header Cache-Control "public, immutable";
    }

    location / {
        proxy_pass          http://django;
        proxy_set_header    Host              $host;
        proxy_set_header    X-Real-IP         $remote_addr;
        proxy_set_header    X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header    X-Forwarded-Proto $scheme;
        proxy_read_timeout  60s;
        proxy_connect_timeout 10s;
        client_max_body_size 10M;
    }
}
```

---

## 6. Frontend Dockerfile (`docker/frontend/prod/Dockerfile`)

```dockerfile
FROM node:20-alpine AS builder
WORKDIR /app
COPY package.json .
RUN npm install
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY docker/frontend/prod/nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

---

## 7. Frontend Nginx Config (`docker/frontend/prod/nginx.conf`)

```nginx
server {
    listen 80;
    root /usr/share/nginx/html;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

---

## 8. Docker Compose (`docker-compose.prod.yml`)

```yaml
services:
  nginx:
    image: nginx:1.25-alpine
    ports:
      - "80:80"
    volumes:
      - ./docker/backend/prod/nginx.conf:/etc/nginx/conf.d/default.conf:ro
      - static_volume:/app/staticfiles:ro
    depends_on:
      web:
        condition: service_healthy
    restart: unless-stopped

  web:
    build:
      context: ./Backend
      dockerfile: ../docker/backend/prod/Dockerfile
    expose:
      - "8000"
    volumes:
      - static_volume:/app/staticfiles
    env_file:
      - ./Backend/.env
    environment:
      DJANGO_SETTINGS_MODULE: config.settings.prod
    depends_on:
      db:
        condition: service_healthy
      redis:
        condition: service_healthy
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/v1/health/"]
      interval: 30s
      timeout: 10s
      retries: 3
    command: >
      sh -c "python manage.py migrate --noinput &&
             gunicorn config.wsgi:application
             --bind 0.0.0.0:8000
             --workers 4
             --worker-class sync
             --timeout 60
             --access-logfile -
             --error-logfile -"

  frontend:
    build:
      context: ./Frontend/frontend
      dockerfile: ../../docker/frontend/prod/Dockerfile
    expose:
      - "80"
    restart: unless-stopped

  db:
    image: postgres:16-alpine
    volumes:
      - postgres_data:/var/lib/postgresql/data
    env_file:
      - ./Backend/.env
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $$POSTGRES_USER -d $$POSTGRES_DB"]
      interval: 5s
      timeout: 5s
      retries: 5
    restart: unless-stopped

  redis:
    image: redis:7-alpine
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 5s
      retries: 5
    restart: unless-stopped

volumes:
  postgres_data:
  static_volume:
```

---

## 9. Deploy Steps

```bash
# 1. SSH into your server and clone the repo
git clone <repo-url>
cd Flash-Sale-Inventory

# 2. Create all the files listed in section 1–8 above

# 3. Build and start
docker compose -f docker-compose.prod.yml up --build -d

# 4. Run migrations
docker compose -f docker-compose.prod.yml run --rm web python manage.py migrate

# 5. Create superuser
docker compose -f docker-compose.prod.yml run --rm web python manage.py createsuperuser

# 6. Verify
curl http://localhost/api/v1/health/
```

---

## Access URLs

| URL | Description |
|---|---|
| `http://<host>/` | React frontend |
| `http://<host>/api/v1/health/` | Health check |
| `http://<host>/swagger/` | Swagger UI |
| `http://<host>/admin/` | Django admin |

---

## Notes

- The `gunicorn` worker count (`--workers 4`) should be set to `2 × CPU cores + 1`
- For HTTPS, put a reverse proxy (e.g. Nginx + Certbot, or AWS ALB) in front
- SSE (`/api/v1/events/stream/`) requires a proxy with `proxy_read_timeout` of at least 60s and `proxy_buffering off`
- Never commit `Backend/.env` — it contains secrets
