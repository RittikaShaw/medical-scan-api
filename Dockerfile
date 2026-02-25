FROM python:3.11-slim

WORKDIR /app

# Install minimal system dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    gcc \
    && apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Set environment variables
ENV PORT=8000

# Copy requirements and install Python packages
COPY requirements.txt .
RUN pip install -r requirements.txt

# Copy application code
COPY . .

# Expose port
EXPOSE $PORT

# Start application
CMD uvicorn app.main:app --host 0.0.0.0 --port $PORT