import type { Metadata } from '../types/api'

const LABELS: Record<string, string> = {
  invoice_number: 'Número de factura',
  iban: 'IBAN',
  nif_cif: 'NIF / CIF',
  withholding_amount: 'Retención IRPF',
  skills: 'Competencias',
  years_experience: 'Años de experiencia',
  urgency: 'Urgencia',
  action_required: 'Acción necesaria',
  ticket_number: 'Número de ticket',
  duration: 'Duración',
  notice_period: 'Preaviso',
  due_date: 'Fecha de vencimiento',
}

export function metadataLabel(key: string): string {
  const known = LABELS[key]
  if (known) return known
  const text = key.replaceAll('_', ' ').trim()
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export interface MetadataRow {
  id: string
  key: string
  text: string
  /** Valor original: permite conservar el tipo si no se edita. */
  original?: unknown
}

export function valueToText(value: unknown): string {
  if (Array.isArray(value) && value.every((item) => typeof item !== 'object')) {
    return value.join(', ')
  }
  if (value !== null && typeof value === 'object') return JSON.stringify(value)
  return typeof value === 'number' ? String(value).replace('.', ',') : String(value ?? '')
}

export const toRows = (metadata: Metadata): MetadataRow[] =>
  Object.entries(metadata).map(([key, value]) => ({
    id: key,
    key,
    text: valueToText(value),
    original: value,
  }))

/** Reconstruye los metadatos manteniendo números y listas. Las filas vacías se eliminan. */
export function fromRows(rows: MetadataRow[]): Metadata {
  const result: Metadata = {}
  for (const row of rows) {
    const key = row.key.trim()
    const text = row.text.trim()
    if (!key || !text) continue
    result[key] = textToValue(text, row.original)
  }
  return result
}

function textToValue(text: string, original: unknown): unknown {
  if (original !== undefined && text === valueToText(original)) return original
  if (typeof original === 'number') {
    const number = Number(text.replace(',', '.'))
    return Number.isFinite(number) ? number : text
  }
  if (Array.isArray(original)) {
    return text
      .split(',')
      .map((item) => item.trim())
      .filter(Boolean)
  }
  return text
}
