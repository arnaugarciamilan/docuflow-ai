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
├── .gitignore                         Fase 1
├── ruff.toml                          Fase 2
├── docker-compose.yml                 Fase 4
├── README.md                          Fase 4
├── docs/
│   └── ARCHITECTURE.md                Fase 1
├── backend/
│   ├── .env.example                   Fase 1
│   ├── requirements.txt               Fase 1
│   ├── requirements-dev.txt           Fase 2
│   ├── pytest.ini                     Fase 2
│   ├── config.py                      Fase 1
│   ├── database.py                    Fase 1
│   ├── models.py                      Fase 1
│   ├── schemas.py                     Fase 1
│   ├── main.py                        Fase 2
│   ├── services/
│   │   ├── __init__.py                Fase 2
│   │   ├── gemini_client.py           Fase 2  cliente, reintentos y errores
│   │   ├── pipeline.py                Fase 2  orquesta cada documento
│   │   ├── storage.py                 Fase 2  validación de archivos
│   │   ├── document_service.py        Fase 2  consultas compartidas
│   │   ├── ai_extractor.py            Fase 2
│   │   ├── guardrails.py              Fase 2
│   │   ├── agent_service.py           Fase 2
│   │   ├── automation_service.py      Fase 2
│   │   └── export_service.py          Fase 2
│   ├── tests/                         Fase 2
│   └── uploads/                       Se crea al arrancar
└── frontend/
    ├── package.json, vite.config.ts, tsconfig*.json, index.html     Fase 3
    └── src/
        ├── main.tsx, App.tsx, index.css                             Fase 3
        ├── types/, api/, hooks/, lib/, test/                        Fase 3
        └── components/
            ├── Layout.tsx, Toaster.tsx, ui.tsx                      Fase 3
            ├── DocumentsView.tsx, DocumentsTable.tsx                Fase 3
            ├── UploadDropzone.tsx, IngestQueue.tsx                  Fase 3
            ├── PipelineProgress.tsx, StatusBadge.tsx                Fase 3
            ├── SplitReviewModal.tsx, DocumentPreview.tsx            Fase 3
            ├── ReviewForm.tsx, ConfidenceField.tsx                  Fase 3
            ├── MetadataEditor.tsx                                   Fase 3
            ├── AnalyticsView.tsx                                    Fase 4
            ├── AgentDrawer.tsx                                      Fase 4
            └── AutomationsView.tsx                                  Fase 4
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
| Webhooks con protección SSRF | Se bloquean redes privadas y se conecta a la IP ya comprobada, sin seguir redirecciones. |
| Bucle de herramientas manual | Permite validar argumentos, limitar vueltas y mostrar en la interfaz de dónde sale cada cifra. |
| Logs independientes | Borrar una regla o un documento no borra su historial de ejecuciones. |
| Fallback a SQLite configurable | Cómodo en local. En producción conviene `DB_FALLBACK_TO_SQLITE=false` para no repartir datos entre dos bases. |

## Límites conocidos

- Las tablas se crean con `create_all`, que no modifica tablas existentes. Para evolucionar
  el esquema en producción haría falta añadir Alembic.
- El pipeline vive en el proceso de la API. Está pensado para un solo proceso de Uvicorn;
  para escalar haría falta una cola externa. Tras un reinicio, los documentos a medias pasan
  a error y se pueden reintentar.
- No hay autenticación: todas las personas que acceden ven los mismos documentos.
