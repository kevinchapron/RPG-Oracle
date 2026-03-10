# syntax=docker/dockerfile:1
FROM python:3.11-slim

# System deps for pymupdf / psycopg
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libpq-dev \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies with BuildKit cache mount
# The cache persists between builds on this host — packages are never re-downloaded
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt

# Copy source code (frontend is built and served separately)
COPY app.py .
COPY builder/ ./builder/
COPY models/ ./models/
COPY pdf_cache/ ./pdf_cache/

EXPOSE 8000

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
