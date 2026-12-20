# Server-stage Dockerfile (unverified on laptop pilot; run on a Docker host).
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HUB_OFFLINE=1

COPY requirements.txt .
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.16.0+cpu \
    && pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY scripts ./scripts

RUN mkdir -p /app/data/uploads /app/data/chroma
EXPOSE 8000

# CRITICAL: MUST run with --workers 1 because ChromaDB PersistentClient is not multi-process safe.
CMD ["uvicorn", "app.api.server:get_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
