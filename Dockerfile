# ---- 1. build the web app ----
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. API + voice models, serving the web app on one port ----
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install -r requirements.txt
COPY backend/app ./app
COPY backend/models ./models
COPY backend/demo ./demo
COPY --from=web /web/dist ./static
# /data must be writable when the host runs the container as a non-root user (e.g. Hugging Face Spaces).
RUN mkdir -p /data && chmod 777 /data
ENV DATA_DIR=/data HOME=/tmp
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:3000/api/status')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "3000"]
