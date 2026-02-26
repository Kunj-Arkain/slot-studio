FROM python:3.11-slim

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir gunicorn

# Copy project
COPY . .

# Create output directories
RUN mkdir -p output/recon data/regulations/us_states

# Railway sets PORT env var
EXPOSE ${PORT:-8080}

# Run Flask via gunicorn
CMD gunicorn web_app:app --bind 0.0.0.0:${PORT:-8080} --workers 2 --timeout 600 --threads 4
