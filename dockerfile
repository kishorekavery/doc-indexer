FROM python:3.12-slim

WORKDIR /app

# Install uv
RUN pip install --no-cache-dir uv

# Copy dependency files first
COPY pyproject.toml uv.lock ./

# Install dependencies
RUN uv sync --frozen

# Copy application code
COPY . .

# Set PYTHONPATH to include src
ENV PYTHONPATH=/app/src

EXPOSE 8003

CMD ["uv", "run", "uvicorn", "web.ui:app", "--host", "0.0.0.0", "--port", "8003"]

