import type { DocumentStatus, DocumentType, PipelineStage } from '../types/api'

export const TYPE_LABELS: Record<DocumentType, string> = {
  factura: 'Factura',
  curriculum: 'Currículum',
  correo: 'Correo',
  contrato: 'Contrato',
  otro: 'Otro',
}

export const STATUS_LABELS: Record<DocumentStatus, string> = {
  processing: 'Procesando',
  needs_review: 'Por revisar',
  auto_approved: 'Aprobado por reglas',
  verified: 'Verificado',
  failed: 'Con error',
}

export const STAGES: { stage: PipelineStage; label: string }[] = [
  { stage: 'uploading', label: 'Subiendo' },
  { stage: 'extracting', label: 'Extrayendo con Gemini' },
  { stage: 'validating', label: 'Validando guardrails' },
  { stage: 'saved', label: 'Guardado' },
]

export const isFinished = (stage: PipelineStage) => stage === 'saved' || stage === 'failed'

export type Tone = 'ok' | 'warn' | 'bad'

export function confidenceTone(value: number): Tone {
  if (value >= 0.85) return 'ok'
  return value >= 0.6 ? 'warn' : 'bad'
}

export const formatPercent = (value: number) => `${Math.round(value * 100)} %`

export function formatMoney(value: number | null, currency: string | null): string {
  if (value === null) return ''
  // useGrouping: en español, las cifras de cuatro dígitos salen sin punto por defecto.
  const options: Intl.NumberFormatOptions = {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
    useGrouping: 'always',
  }
  if (currency) {
    try {
      return new Intl.NumberFormat('es-ES', { ...options, style: 'currency', currency }).format(
        value,
      )
    } catch {
      // La divisa la extrae la IA: si no es válida, se enseña solo el número.
    }
  }
  return new Intl.NumberFormat('es-ES', options).format(value)
}

/** Fecha ISO sin hora. Se formatea en UTC para que no cambie de día. */
export function formatDate(value: string | null): string {
  if (!value) return ''
  return new Date(`${value}T00:00:00Z`).toLocaleDateString('es-ES', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  })
}

export const formatDateTime = (value: string) =>
  new Date(value).toLocaleString('es-ES', { dateStyle: 'medium', timeStyle: 'short' })

/** Texto editable de un importe: coma decimal y sin separador de miles. */
export const amountToInput = (value: number | null) =>
  value === null ? '' : value.toFixed(2).replace('.', ',')

/**
 * Interpreta un importe escrito a mano: "1.234,56", "1234.56" y "1.234" (mil doscientos).
 * Devuelve null si está vacío y undefined si no se entiende.
 */
export function parseAmount(text: string): number | null | undefined {
  let value = text.replace(/[\s€]/g, '')
  if (!value) return null
  if (value.includes(',')) {
    if (!/^-?(\d+|\d{1,3}(\.\d{3})+),\d*$/.test(value)) return undefined
    value = value.replaceAll('.', '').replace(',', '.')
  } else if (/^-?[1-9]\d{0,2}(\.\d{3})+$/.test(value)) {
    value = value.replaceAll('.', '')
  }
  return /^-?\d+(\.\d*)?$/.test(value) ? Number(value) : undefined
}

export function formatDuration(minutes: number): string {
  const total = Math.round(minutes)
  const hours = Math.floor(total / 60)
  if (!hours) return `${total} min`
  return total % 60 ? `${hours} h ${total % 60} min` : `${hours} h`
}

export const formatSeconds = (milliseconds: number) =>
  `${(milliseconds / 1000).toLocaleString('es-ES', { maximumFractionDigits: 1 })} s`

export const documentName = (document: {
  title: string | null
  original_filename: string | null
}) => document.title ?? document.original_filename ?? 'Texto pegado'
