# Use Python 3.12 slim image as base
FROM python:3.12-slim

# Set working directory
WORKDIR /app

# Install system dependencies
# - ffmpeg: required for audio processing (faster-whisper, ffmpeg-python)
# - build-essential: required for building some Python packages
# - curl: useful for health checks
RUN apt-get update && apt-get install -y \
    ffmpeg \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install uv for fast Python package management
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Install dependencies using uv
RUN uv sync --frozen

# Copy application code
COPY . .

# Expose the webhook port
EXPOSE 3002

# Set Python path to include the src directory
ENV PYTHONPATH=/app

# Use uv to run the application
CMD ["uv", "run", "python", "src/app/bot.py"]
