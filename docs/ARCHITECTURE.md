# Arquitectura de DocuFlow AI

## Visión general

```mermaid
flowchart LR
    UI["Frontend<br/>React + Vite"] -->|REST| API["FastAPI<br/>main.py"]

    subgraph Pipeline["Pipeline de ingesta"]
        EXT["ai_extractor<br/>Gemini multimodal"] --> GR["guardrails<br/>reglas deterministas"]
        GR --> SAVE["Guardado"]
        SAVE --> AUTO["automation_service<br/>reglas"]
    end

    API --> EXT
    API --> AGENT["agent_service<br/>Function Calling"]
    API --> EXPORT["export_service<br/>CSV / XLSX"]
    API --> FILES[("uploads/")]

    EXT <--> GEMINI["Gemini API"]
    AGENT <--> GEMINI
    SAVE --> DB[("PostgreSQL<br/>o SQLite")]
    AGENT -->|consultas de solo lectura| DB
    EXPORT --> DB
    AUTO --> HOOK["Webhook externo<br/>o endpoint de prueba"]
    AUTO -->|log| DB
```

## Árbol de archivos

```text
docuflow-ai/
├── .gitignore
├── ruff.toml
├── Dockerfile                         imagen única para la demo
├── render.yaml
├── docker-compose.yml
├── README.md
├── docs/
│   └── ARCHITECTURE.md
├── backend/
│   ├── .env.example
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── pytest.ini
│   ├── config.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   ├── main.py
│   ├── dependencies.py
│   ├── demo/                          documentos de ejemplo
│   ├── services/
│   │   ├── __init__.py
│   │   ├── gemini_client.py  cliente, reintentos y errores
│   │   ├── pipeline.py  orquesta cada documento
│   │   ├── storage.py  validación de archivos
│   │   ├── document_service.py  consultas compartidas
│   │   ├── ai_extractor.py
│   │   ├── guardrails.py
│   │   ├── agent_service.py
│   │   ├── automation_service.py
│   │   ├── demo_service.py
│   │   └── export_service.py
│   ├── tests/
│   └── uploads/                       Se crea al arrancar
└── frontend/
    ├── Dockerfile, nginx.conf
    ├── package.json, vite.config.ts, tsconfig*.json, index.html
    └── src/
        ├── main.tsx, App.tsx, index.css
        ├── types/, api/, hooks/, lib/, test/
        └── components/
            ├── Layout.tsx, Toaster.tsx, ui.tsx
            ├── DocumentsView.tsx, DocumentsTable.tsx
            ├── UploadDropzone.tsx, IngestQueue.tsx
            ├── PipelineProgress.tsx, StatusBadge.tsx
            ├── SplitReviewModal.tsx, DocumentPreview.tsx
            ├── ReviewForm.tsx, ConfidenceField.tsx
            ├── MetadataEditor.tsx
            ├── AnalyticsView.tsx, HorizontalBars.tsx
            ├── AgentDrawer.tsx, AgentMarkdown.tsx
            ├── AgentSources.tsx
            └── AutomationsView.tsx, RuleForm.tsx, AutomationLogs.tsx
```

## Modelo de datos

```mermaid
erDiagram
    documents ||--o{ automation_logs : genera
    automation_rules ||--o{ automation_logs : dispara

    documents {
        uuid id PK
        string pipeline_stage
        string document_type
        float confidence_score
        json field_confidences
        date document_date
        numeric amount
        json extra_metadata
        string entity_name_key
        string invoice_number_key
        bool needs_review
        json anomalies
        bool was_flagged
        datetime verified_at
    }
    automation_rules {
        uuid id PK
        string name
        bool is_active
        string match_mode
        json conditions
        string action_type
        string webhook_url
    }
    automation_logs {
        uuid id PK
        uuid rule_id FK
        uuid document_id FK
        string rule_name
        json payload
        int status_code
        bool success
    }
```

## Estados de un documento

`pipeline_stage` es el progreso técnico que se ve durante la subida. `status` es el estado
de negocio y se calcula a partir de otras columnas.

```mermaid
stateDiagram-v2
    [*] --> uploading
    uploading --> extracting
    extracting --> validating
    validating --> saved
    uploading --> failed
    extracting --> failed
    validating --> failed

    state saved {
        [*] --> auto_approved : sin alertas
        [*] --> needs_review : con alertas
        needs_review --> verified : aprobación humana
        auto_approved --> verified : aprobación humana
    }
```

## Decisiones de diseño

| Decisión | Motivo |
| --- | --- |
| Dos esquemas de extracción | La API de Gemini Developer rechaza `dict[str, Any]` en `response_schema`. `GeminiExtraction` es explícito y `to_domain()` lo convierte en `DocumentExtraction`, que sí tiene diccionarios. |
| SQLAlchemy síncrono | FastAPI ejecuta los endpoints síncronos en un pool de hilos. Un solo código sirve para PostgreSQL y SQLite. |
| `status` calculado | Al no guardarse, no puede contradecir a `needs_review` ni a `verified_at`. |
| `was_flagged` y `resolved_anomalies` | Aprobar limpia las alertas. Sin estas columnas se perdería la auditoría y la tasa de automatización subiría al revisar a mano. |
| Claves normalizadas para duplicados | "ACME, S.L." y "Acme SL" son el mismo proveedor. Se recalculan en cada guardado. |
| Importes en `NUMERIC(14,2)` | Evita que se acumulen errores de coma flotante en las sumas de PostgreSQL. |
| Euros separados de otras divisas | Sumar divisas distintas daría un total falso. |
| Retención de IRPF en la validación | Una factura de un profesional suma base + IVA − IRPF. Sin tenerlo en cuenta, todas parecerían erróneas. |
| Validación en serie | La extracción va en paralelo, pero los guardrails se ejecutan de uno en uno: así se detectan dos facturas iguales del mismo lote. |
| Tipo de archivo según el contenido | La extensión y el tipo que declara el navegador se pueden falsificar. |
| Las reglas esperan a la revisión | Un documento con alertas puede tener datos erróneos: el webhook se envía al resolverlas. Solo salen antes las reglas que piden «Necesita revisión». Cada regla se entrega una vez por documento. |
| Confianza por campo en los guardrails | Una confianza global alta puede esconder un importe dudoso. Si una persona corrige el campo, su puntuación se descarta. |
| Webhooks con protección SSRF | Se bloquean redes privadas y se conecta a la IP ya comprobada, sin seguir redirecciones. |
| Bucle de herramientas manual | Permite validar argumentos, limitar vueltas y mostrar en la interfaz de dónde sale cada cifra. |
| Razonamiento bajo y modelo de reserva | Con el nivel por defecto, Gemini 3.8 Flash agotaba el tiempo de espera (504). |
| Una petición por archivo desde la interfaz | El avance y los errores de cada archivo son independientes, aunque la API admite lotes. |
| Estado de la interfaz en la URL | Se puede enlazar un documento abierto y el botón Atrás funciona. |
| Una base de datos SQLite por visitante en la demo | Aísla a los visitantes sin cuentas ni filtros por usuario, y se borra eliminando un archivo. |
| Logs independientes | Borrar una regla o un documento no borra su historial de ejecuciones. |
| Fallback a SQLite configurable | Cómodo en local. En producción conviene `DB_FALLBACK_TO_SQLITE=false` para no repartir datos entre dos bases. |

## Límites conocidos

- Las tablas se crean con `create_all`, que no modifica tablas existentes. Para evolucionar
  el esquema en producción haría falta añadir Alembic.
- El pipeline vive en el proceso de la API. Está pensado para un solo proceso de Uvicorn;
  para escalar haría falta una cola externa. Tras un reinicio, los documentos a medias pasan
  a error y se pueden reintentar.
- No hay autenticación: fuera del modo demo, todas las personas que acceden ven los mismos
  documentos.
- Los límites de la demo se cuentan en memoria: se reinician con el servicio.
