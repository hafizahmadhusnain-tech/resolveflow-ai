FROM node:24-bookworm-slim AS dashboard
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM python:3.13.17-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr-eng \
    && mkdir /opt/tessdata && cp /usr/share/tesseract-ocr/*/tessdata/eng.traineddata /opt/tessdata/ \
    && rm -rf /var/lib/apt/lists/*
ENV TESSDATA_PREFIX=/opt/tessdata
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements-backend.txt .
RUN pip install --no-cache-dir -r requirements-backend.txt
COPY backend backend
COPY --from=dashboard /ui/dist frontend/dist
COPY migrations migrations
COPY alembic.ini .
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=6s --start-period=45s --retries=3 CMD ["python","-c","import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8000')+'/health/ready',timeout=5).close()"]
CMD ["uvicorn","backend.main:create_app","--factory","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers","--limit-concurrency","80","--timeout-keep-alive","5"]
