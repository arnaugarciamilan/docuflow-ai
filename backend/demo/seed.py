"""Documentos de ejemplo de la demo pública. Personas, empresas y datos son inventados.

Los datos extraídos están escritos a mano para no gastar cuota de IA en cada arranque.
Los guardrails y las automatizaciones sí se ejecutan de verdad sobre ellos.
"""

from datetime import date
from typing import Any


def invoice(
    filename: str,
    title: str,
    entity: str,
    number: str | None,
    day: date,
    subtotal: float,
    tax: float,
    amount: float,
    category: str,
    summary: str,
    **overrides: Any,
) -> dict[str, Any]:
    metadata = {"invoice_number": number} | overrides.pop("extra_metadata", {})
    return {
        "filename": filename,
        "document_type": "factura",
        "confidence_score": 0.96,
        "field_confidences": {
            "entity_name": 0.98,
            "document_date": 0.97,
            "amount": 0.99,
            "category": 0.86,
        },
        "title": title,
        "entity_name": entity,
        "document_date": day,
        "subtotal": subtotal,
        "tax_amount": tax,
        "amount": amount,
        "currency": "EUR",
        "category": category,
        "summary": summary,
        "language": "es",
        "extra_metadata": {key: value for key, value in metadata.items() if value is not None},
    } | overrides


def text_document(
    text: str, document_type: str, title: str, entity: str, category: str, summary: str, **more: Any
) -> dict[str, Any]:
    return {
        "text": text,
        "document_type": document_type,
        "confidence_score": 0.93,
        "field_confidences": {
            "entity_name": 0.97,
            "document_date": 0.9 if more.get("document_date") else 0.0,
            "amount": 0.0,
            "category": 0.84,
        },
        "title": title,
        "entity_name": entity,
        "category": category,
        "summary": summary,
        "language": "es",
    } | more


HOSTING = invoice(
    "hosting-diciembre.pdf",
    "Factura de hosting de diciembre",
    "Nubalia Hosting SL",
    "NH-2026/118",
    date(2026, 12, 1),
    1000.0,
    210.0,
    1210.0,
    "Software",
    "Servidor dedicado, copias de seguridad y renovación de cuatro dominios.",
)

# En orden de llegada: el duplicado se detecta porque el original ya está guardado.
DOCUMENTS: list[dict[str, Any]] = [
    invoice(
        "portatil.pdf",
        "Portátil para diseño",
        "Tecnomar SL",
        "T-88123",
        date(2026, 11, 12),
        1120.0,
        235.2,
        1355.2,
        "Equipamiento",
        "Compra de un portátil de 14 pulgadas y su base de conexión.",
    ),
    invoice(
        "campana-anuncios.pdf",
        "Campaña de anuncios de noviembre",
        "Mitjans Blaus SL",
        "MB-26-207",
        date(2026, 11, 20),
        860.0,
        180.6,
        1040.6,
        "Marketing",
        "Gestión de campaña e inversión en anuncios digitales.",
    ),
    HOSTING,
    invoice(
        "alquiler-oficina.pdf",
        "Alquiler de oficina de diciembre",
        "Locales Llevant SA",
        "LL-1212",
        date(2026, 12, 3),
        1450.0,
        304.5,
        1754.5,
        "Alquiler",
        "Mensualidad de diciembre del alquiler de la oficina.",
    ),
    text_document(
        "Laia Font Riera\nDesarrolladora frontend\n\n"
        "Experiencia\n"
        "- Frontend en Botiga Clara (2022 - actualidad). Tienda online con React y TypeScript.\n"
        "- Maquetadora en Estudi Nord (2020 - 2022). HTML, CSS y accesibilidad.\n\n"
        "Formación\nCFGS Desarrollo de Aplicaciones Web, 2020\n\n"
        "Competencias\nReact, TypeScript, CSS, accesibilidad, Figma\n\n"
        "Idiomas\nCatalán, castellano e inglés (B2)",
        "curriculum",
        "Currículum de Laia Font",
        "Laia Font Riera",
        "Desarrollo",
        "Desarrolladora frontend con seis años de experiencia en React y accesibilidad.",
        extra_metadata={
            "skills": ["React", "TypeScript", "CSS", "Accesibilidad", "Figma"],
            "years_experience": 6,
        },
    ),
    text_document(
        "Pol Vidal Serra\nAnalista de datos\n\n"
        "Experiencia\n"
        "- Analista de datos en Logística Alba (2023 - actualidad). SQL, Python y Power BI.\n\n"
        "Formación\nGrado en Estadística, 2023\n\n"
        "Competencias\nPython, SQL, Power BI, estadística",
        "curriculum",
        "Currículum de Pol Vidal",
        "Pol Vidal Serra",
        "Datos",
        "Analista de datos con tres años de experiencia en SQL, Python y Power BI.",
        extra_metadata={
            "skills": ["Python", "SQL", "Power BI", "Estadística"],
            "years_experience": 3,
        },
    ),
    text_document(
        "CONTRATO DE MANTENIMIENTO WEB\n\n"
        "En Mataró, a 9 de diciembre de 2026.\n\n"
        "De una parte, Hotel Mar i Pi SL, como cliente. De otra, Cliente de Ejemplo SL, "
        "como proveedor.\n\n"
        "1. Objeto. Mantenimiento de la web del cliente: actualizaciones, copias de seguridad "
        "y hasta cuatro horas mensuales de cambios.\n"
        "2. Duración. Doce meses desde el 1 de enero de 2027, prorrogables.\n"
        "3. Precio. 180 € al mes más IVA.\n"
        "4. Preaviso. Un mes antes del vencimiento.",
        "contrato",
        "Contrato de mantenimiento web",
        "Hotel Mar i Pi SL",
        "Servicios",
        "Mantenimiento web durante doce meses por 180 € al mes más IVA.",
        document_date=date(2026, 12, 9),
        extra_metadata={"duration": "12 meses", "notice_period": "1 mes"},
    ),
    invoice(
        "diseno-web.pdf",
        "Diseño de página de aterrizaje",
        "Estudi Garbí",
        "EG-2026-041",
        date(2026, 12, 15),
        1000.0,
        210.0,
        1060.0,
        "Marketing",
        "Diseño web, adaptación a móvil e iconos. Incluye una retención de IRPF del 15 %.",
        extra_metadata={"withholding_amount": 150.0},
    ),
    invoice(
        "papeleria.pdf",
        "Material de oficina",
        "Papelería Tramuntana SL",
        "PT-2026/0318",
        date(2026, 12, 18),
        225.0,
        47.25,
        292.25,
        "Oficina",
        "Papel, tóner y carpetas archivadoras.",
    ),
    invoice(
        "ticket-comida.jpg",
        "Ticket de comida de equipo",
        "Cafetería El Port",
        None,
        date(2026, 12, 18),
        56.0,
        5.6,
        61.6,
        "Dietas",
        "Cuatro menús del día.",
        confidence_score=0.74,
        field_confidences={
            "entity_name": 0.81,
            "document_date": 0.72,
            "amount": 0.9,
            "category": 0.58,
        },
        extra_metadata={"ticket_number": "5521"},
    ),
    HOSTING | {"filename": "hosting-diciembre.pdf", "display_name": "hosting-diciembre (1).pdf"},
    text_document(
        "De: Marta Soler <marta@ejemplo.com>\n"
        "Asunto: Presupuesto para rediseñar la web\n\n"
        "Hola:\n\n"
        "Queremos rediseñar la web de la tienda antes de marzo. ¿Nos podéis enviar un "
        "presupuesto antes del viernes? Necesitamos catálogo, reservas y versión en inglés.\n\n"
        "Gracias,\nMarta Soler",
        "correo",
        "Solicitud de presupuesto web",
        "Marta Soler",
        "Ventas",
        "Pide presupuesto para rediseñar una tienda online antes del viernes.",
        extra_metadata={"urgency": "alta", "action_required": "Enviar presupuesto"},
    ),
]

RULE: dict[str, Any] = {
    "name": "Avisar de facturas de más de 1.000 €",
    "conditions": [
        {"field": "document_type", "operator": "eq", "value": "factura"},
        {"field": "amount", "operator": "gt", "value": 1000.0},
    ],
    "action_type": "internal_test",
}
