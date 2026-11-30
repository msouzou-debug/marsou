# Front end build
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# API + built front end in one image
FROM python:3.13-slim
WORKDIR /srv/backend
RUN apt-get update && apt-get install -y --no-install-recommends fonts-liberation ffmpeg && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=web /web/dist /srv/frontend/dist
ENV FRONTEND_DIST=/srv/frontend/dist
RUN useradd -r esocial && mkdir -p /srv/media && chown esocial /srv/media
USER esocial
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed --reference && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
