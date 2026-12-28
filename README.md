# DocuFlow AI

Plataforma que convierte facturas, currículums, contratos y correos en datos fiables. Gemini
lee el documento, unas reglas deterministas en Python comprueban el resultado y una persona
revisa solo lo que no cuadra.

**[Probar la demo](https://docuflow-ai-3tn7.onrender.com)**: no pide registro. Si lleva un rato sin visitas, tarda
alrededor de un minuto en despertar.

![Revisión de una factura cuyo total no coincide con la suma](docs/img/revision.png)

## Qué hace

- **Extracción multimodal.** Lee PDF, imágenes y texto con Gemini y devuelve datos tipados
  mediante structured outputs. Admite varios archivos a la vez y muestra el avance de cada uno.
- **Guardrails deterministas.** Comprueba que los importes cuadren (también con retención de
  IRPF), busca duplicados y marca los datos que faltan o con poca confianza, campo a campo.
- **Revisión humana.** Pantalla dividida con el original y los datos, confianza por campo,
  anomalías e historial de lo ya resuelto.
- **Agente analítico.** Responde preguntas sobre los documentos con function calling. Las
  cifras salen de consultas a la base de datos, y cada respuesta muestra cuáles se hicieron.
- **Automatizaciones.** Reglas del tipo «si es una factura de más de 1.000 €, avisa a este
  webhook», con un historial de lo enviado y lo recibido. Si un documento necesita revisión,
  sus datos no salen hasta que alguien la resuelve.
- **Dashboard y exportación.** Gasto por categoría, tasa de automatización, y descarga en
  Excel o CSV.

| Dashboard | Automatizaciones |
| --- | --- |
| ![Dashboard con el gasto por categoría](docs/img/dashboard.png) | ![Reglas y ejecuciones](docs/img/automatizaciones.png) |

Las capturas usan documentos inventados y respuestas de Gemini simuladas.

## Arquitectura

```mermaid
flowchart LR
    UI["React + Vite"] -->|REST| API["FastAPI"]

    subgraph Pipeline["Pipeline de cada documento"]
        EXT["Extracción<br/>Gemini multimodal"] --> GR["Guardrails<br/>Python"]
        GR --> SAVE["Guardado"]
        SAVE --> AUTO["Reglas"]
    end

    API --> EXT
    API --> AGENT["Agente<br/>function calling"]
    EXT <--> GEMINI["Gemini API"]
    AGENT <--> GEMINI
    AGENT -->|solo lectura| DB
    SAVE --> DB[("PostgreSQL<br/>o SQLite")]
    AUTO --> HOOK["Webhooks"]
```

El modelo de datos, los estados y el motivo de cada decisión están en
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Backend:** Python, FastAPI, Pydantic v2, SQLAlchemy 2.0, `google-genai`, openpyxl.
**Frontend:** React 19, TypeScript, Tailwind CSS 4, TanStack Query, Recharts.

## Ponerlo en marcha

Necesitas una clave de Gemini, que se crea en [Google AI Studio](https://aistudio.google.com/apikey).
Copia `backend/.env.example` como `backend/.env` y escribe la clave en `GEMINI_API_KEY`.

> En el plan gratuito, Google puede usar los datos enviados para mejorar sus productos.
> No subas documentos reales.

### Con Docker

```bash
docker compose up --build
```

La aplicación queda en <http://localhost:8080>, con PostgreSQL incluido.

### En local

Requisitos: Python 3.11 o superior y Node 22.12 o superior.

```bash
# Terminal 1
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload

# Terminal 2
cd frontend
npm install
npm run dev
```

La aplicación queda en <http://localhost:5173> y la documentación de la API en
<http://localhost:8000/docs>. Sin PostgreSQL se usa SQLite automáticamente; para usar
PostgreSQL también en local, arráncalo con `docker compose up -d db`.

## Publicar una demo

El modo demo (`DEMO_MODE=true`) permite enseñar la aplicación sin inicio de sesión. Cada
visitante trabaja en una copia temporal con documentos de ejemplo, no ve lo que suben los
demás y tiene un límite de usos de IA. Los datos de los ejemplos están preparados de antemano;
los documentos que se suben sí pasan por Gemini.

El repositorio incluye un `render.yaml` para el plan gratuito de [Render](https://render.com):

1. En Render, elige **New → Blueprint** y conecta este repositorio.
2. Escribe tu `GEMINI_API_KEY` cuando la pida. Usa una clave de un proyecto sin facturación.
3. Pulsa **Deploy Blueprint**. Cada `push` a `main` vuelve a desplegar.

En ese plan el servicio se duerme tras 15 minutos sin visitas y tarda alrededor de un minuto
en despertar.

## Configuración

Las opciones están comentadas en [`backend/.env.example`](backend/.env.example). Las más útiles:

| Variable | Para qué sirve |
| --- | --- |
| `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL` | Modelo principal y el que se usa si está saturado |
| `GEMINI_THINKING_LEVEL` | Más nivel, más lento. `low` basta para leer documentos |
| `CONFIDENCE_THRESHOLD` | Confianza mínima, global y de cada dato obligatorio, para no pedir revisión |
| `WEBHOOK_ALLOW_PRIVATE_HOSTS` | Permite webhooks a la red local, por ejemplo a un n8n propio |
| `MANUAL_MINUTES_PER_DOCUMENT` | Minutos por documento para estimar el tiempo ahorrado |

## Pruebas

```bash
cd backend && pip install -r requirements-dev.txt && pytest && ruff check .
cd frontend && npm test && npm run lint && npm run build
```

GitHub Actions los ejecuta en cada cambio, con SQLite y con PostgreSQL, y comprueba que la
imagen de Docker arranca.

Los tests del backend simulan Gemini, pero usan base de datos, API y servidor de webhooks
reales. Con `TEST_DATABASE_URL` se ejecutan sobre PostgreSQL; usa una base de datos vacía,
porque borran las tablas al terminar.

## Seguridad

- El tipo de cada archivo se decide por su contenido, no por su extensión.
- Los webhooks no pueden apuntar a redes privadas y no siguen redirecciones.
- El texto de los documentos se trata como datos: el agente solo puede consultar, y sus
  respuestas no muestran enlaces ni imágenes.
- Las celdas exportadas no se ejecutan como fórmulas en Excel.

## Límites

- **No hay inicio de sesión.** Para publicarla en internet, usa el modo demo o añade
  autenticación.
- El pipeline funciona en un solo proceso. Para escalar haría falta una cola externa.
- Las tablas se crean al arrancar, sin migraciones.
