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
COPY migrations migrations
COPY alembic.ini .
USER 10001
CMD ["uvicorn","backend.main:create_app","--factory","--host","0.0.0.0","--port","8000"]
