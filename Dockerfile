# Multi-stage Dockerfile for single-origin Render Free Web Service
# Stage 1: Build React + Vite frontend
FROM node:22-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Slim Python runtime serving FastAPI + frontend/dist
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    SQLITE_DB_PATH=/tmp/uav_telemetry.db \
    PUBLIC_DEMO_MODE=true \
    ALLOW_REMOTE_UPLOADS=true \
    MAX_UPLOAD_MB=10

WORKDIR /app
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/ ./backend/
COPY data_samples/ ./data_samples/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

RUN useradd --create-home --shell /bin/bash appuser
USER appuser

EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
