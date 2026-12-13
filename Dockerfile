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
COPY backend/models ./models
# Offline translation model (847 MB, too big for git). Used from backend/models/translate when it is there
# (python3 backend/get_translate_model.py), else downloaded now, checksum-verified. If that fails the build
# goes on: the app then translates only with a key. --build-arg LOCAL_TRANSLATE=0 skips it (smaller image).
ARG LOCAL_TRANSLATE=1
COPY backend/get_translate_model.py .
RUN if [ "$LOCAL_TRANSLATE" = "1" ]; then \
      python get_translate_model.py /app/models/translate \
      || { echo "WARNING: no offline translation model in this image"; rm -rf /app/models/translate; }; \
    else rm -rf /app/models/translate; fi
# Offline speech-to-text models, Hindi and Telugu (138 MB each) and English (132 MB, from a 104 MB archive), over
# GitHub's file limit. Same pattern: used from backend/models/stt when there (python3 backend/get_stt_models.py),
# else downloaded now, checksum-verified. A language whose files fail is left out (the script deletes them) and the
# build goes on; with none, new recordings get words only from Sarvam. --build-arg LOCAL_STT=0 skips it.
ARG LOCAL_STT=1
COPY backend/get_stt_models.py .
RUN if [ "$LOCAL_STT" = "1" ]; then \
      python get_stt_models.py /app/models/stt \
      || { echo "WARNING: some offline speech-to-text models are missing from this image"; \
           find /app/models/stt \( -name '*.part' -o -name '*.tar.bz2' \) -delete; }; \
    else rm -rf /app/models/stt; fi
COPY backend/app ./app
COPY backend/demo ./demo
COPY --from=web /web/dist ./static
# /data must be writable when the host runs the container as a non-root user (e.g. Hugging Face Spaces).
RUN mkdir -p /data && chmod 777 /data
ENV DATA_DIR=/data HOME=/tmp
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:3000/api/status')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "3000"]
