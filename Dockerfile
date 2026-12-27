# Imagen única para desplegar: la API sirve también el frontend compilado.
# Para desarrollo con PostgreSQL, usa docker-compose.yml.
FROM node:22-alpine AS frontend
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend .
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/*.py ./
COPY backend/services ./services
COPY backend/demo ./demo
COPY --from=frontend /app/dist ./static

RUN useradd --system app && mkdir /data && chown app /data
USER app
ENV STATIC_DIR=/app/static UPLOAD_DIR=/data/uploads SQLITE_PATH=/data/docuflow.db

EXPOSE 8000
# El proxy del proveedor termina HTTPS: --proxy-headers permite marcar la cookie como segura.
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
