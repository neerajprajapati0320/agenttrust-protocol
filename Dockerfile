FROM python:3.12-slim

WORKDIR /app

# Install dependencies first for layer caching.
COPY pyproject.toml README.md ./
COPY agenttrust ./agenttrust
RUN pip install --no-cache-dir .

# Simulated escrow only; this image moves no real money.
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"

CMD ["uvicorn", "agenttrust.api:app", "--host", "0.0.0.0", "--port", "8000"]
