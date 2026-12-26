FROM node:24-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DOBARA_MODEL_DIR=/srv/models DOBARA_DB_PATH=/tmp/dobara.db
WORKDIR /srv/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
# Bake the embedding model into the image, so a cold start needs no download.
RUN python -m app.ml.embedder
COPY backend/samples ./samples
COPY --from=web /web/dist /srv/frontend/dist
RUN useradd --system dobara
USER dobara
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
