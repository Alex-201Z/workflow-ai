# --- Stage 1: build the CSS with Node, then throw Node away -----------------
FROM node:24-alpine AS assets
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY assets ./assets
COPY templates ./templates
# Tailwind scans the apps' templates and template tags for class names.
# Every new app with templates must be listed here, or its classes are missing.
COPY accounts ./accounts
COPY customers ./customers
COPY tickets ./tickets
COPY ai ./ai
COPY dashboard ./dashboard
RUN mkdir -p static/css && npm run build:css

# --- Stage 2: the application image (no Node inside) ------------------------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Dependencies first: this layer stays cached while only the code changes.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
COPY --from=assets /build/static/css/app.css static/css/app.css

# collectstatic needs settings to load; these values are only used at build time.
RUN SECRET_KEY=build-only DATABASE_URL=postgres://u:p@localhost/db \
    python manage.py collectstatic --noinput

# Run as an unprivileged user.
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000
CMD ["sh", "-c", "python manage.py migrate --noinput && gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 60"]
