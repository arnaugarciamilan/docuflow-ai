FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY *.py ./
COPY services ./services
COPY demo ./demo

# La API no se ejecuta como root. /data guarda los archivos subidos.
RUN useradd --system app && mkdir /data && chown app /data
USER app
ENV UPLOAD_DIR=/data/uploads SQLITE_PATH=/data/docuflow.db

EXPOSE 8000
# Un solo proceso: la cola de documentos vive en memoria.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
