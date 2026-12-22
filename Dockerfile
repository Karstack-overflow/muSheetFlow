# --- Frontend build ---
FROM node:22-alpine AS frontend-build

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci

COPY frontend/ .
# Shown on the info page, so that two images of the same version can be told apart.
ARG APP_BUILD=""
RUN APP_BUILD="$APP_BUILD" npm run build

# --- Backend base (also used by docker-compose.yml for development) ---
FROM python:3.15-slim AS backend

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    tesseract-ocr \
    tesseract-ocr-deu \
    tesseract-ocr-eng \
    tesseract-ocr-ita \
    tesseract-ocr-fra \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

ENV DATA_DIR=/app/data
EXPOSE 8000

# --- Production image: API + frontend in one container ---
FROM backend AS runner

# Links the ghcr package to the GitHub repository
LABEL org.opencontainers.image.source=https://github.com/Karstack-overflow/muSheetFlow

COPY backend/ .
COPY --from=frontend-build /frontend/dist ./static
RUN chmod -R a+rX /app

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
