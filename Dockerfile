FROM python:3.12-slim

WORKDIR /app

# Install deps first so this layer is cached unless requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# curl is only here so HEALTHCHECK below has something to hit the API with.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY . .

# Run as a non-root user rather than the container default root.
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/health || exit 1

# Shell form (not exec-array form) so ${PORT:-8000} actually expands —
# most PaaS platforms (Render, Railway, Fly) inject PORT at runtime and
# expect the process to bind to it instead of a hardcoded port.
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
