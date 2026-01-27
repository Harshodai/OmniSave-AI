# Stage 1: Build Frontend
FROM node:20-alpine as frontend-build
WORKDIR /app/frontend

# Copy all files first
COPY apps/frontend/ ./

# Install Playwright and Chromium (for robust Sync)
# We need install-deps for system libraries (libglib, ffmpeg, etc.)
RUN pip install playwright && \
    playwright install --with-deps chromium && \
    playwright install-deps chromium

# Install dependencies (ensure clean install)
RUN npm install

# Build production assets
RUN npm run build > build.log 2>&1 || (cat build.log && exit 1)

# Stage 2: Backend + Final Image
FROM python:3.11-slim

WORKDIR /app

# Install python dependencies
# Note: We use psycopg2-binary so we don't need gcc/libpq-dev
COPY apps/backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy Backend Code
COPY apps/backend/src/ ./src/

# Copy Frontend Build from Stage 1
COPY --from=frontend-build /app/frontend/dist /app/static

# Copy Data (Optimized JSON)
COPY tools/utils/optimized_saved_posts.json ./optimized_saved_posts.json

# Environment Setup
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

# Expose Port
EXPOSE 8000

# Start Unified App
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
