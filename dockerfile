# ─────────────────────────────────────────────
# doc_indexer  —  port 8003
# ─────────────────────────────────────────────
FROM python:3.12-slim

WORKDIR /app

# ── 1. Trust corporate proxy CA (maintwiz.org) ──────────────────────────────
# Only needed when building behind an intercepting proxy (e.g. on the EC2).
# When building locally on Mac with direct internet, leave these commented out.
# COPY maintwiz-ca.crt /usr/local/share/ca-certificates/maintwiz-ca.crt
# RUN update-ca-certificates

# ── 2. Install uv ────────────────────────────────────────────────────────────
RUN pip install --no-cache-dir uv

# ── 3. Install Python dependencies via uv ───────────────────────────────────
COPY pyproject.toml uv.lock ./
ENV UV_HTTP_TIMEOUT=300
RUN uv sync --frozen


# ── 5. Copy application source ───────────────────────────────────────────────
COPY . .

# ── 6. Runtime environment ───────────────────────────────────────────────────
ENV PYTHONPATH=/app/src

EXPOSE 8003

CMD ["uv", "run", "uvicorn", "web.ui:app", "--host", "0.0.0.0", "--port", "8003"]