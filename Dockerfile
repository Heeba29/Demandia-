# Image unique pour l'API, le worker et le planificateur (la commande change dans docker-compose.yml)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY src ./src
COPY run_worker.py ./

RUN useradd --create-home app && mkdir -p /data/uploads && chown -R app:app /data /app
USER app
ENV UPLOAD_DIR=/data/uploads DEMANDIA_ENV=prod

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --retries=12 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=4)"
CMD ["uvicorn", "src.demandia.main:app", "--host", "0.0.0.0", "--port", "8000"]
