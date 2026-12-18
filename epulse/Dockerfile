# ePulse in one image: the screens are built with Node, then served by the Python application.
# Build:  docker compose up -d --build      (see docs/DOCKER.md)
# The two base images can come from a mirror when Docker Hub is not reachable (see docs/DOCKER.md).
ARG NODE_IMAGE=node:20-alpine
ARG PYTHON_IMAGE=python:3.11-slim
FROM ${NODE_IMAGE} AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM ${PYTHON_IMAGE}
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FRONTEND_DIST=/app/frontend/dist EPULSE_PORT=5113
# fonts with Greek for the PDF reports; curl for the health check
RUN apt-get update && apt-get install -y --no-install-recommends fonts-liberation fonts-dejavu-core curl \
    && rm -rf /var/lib/apt/lists/* && useradd --system --uid 10001 --create-home epulse
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
COPY backend/ ./
COPY --from=web /web/dist /app/frontend/dist
RUN install -d -o epulse -g epulse /var/backups/epulse
USER epulse
EXPOSE 5113
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s CMD curl -fs http://127.0.0.1:5113/api/health || exit 1
# database changes first, then the application
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 5113 --workers 2 --proxy-headers --forwarded-allow-ips '*'"]
