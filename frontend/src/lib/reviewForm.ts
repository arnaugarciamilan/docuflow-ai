import type { DocumentChanges, DocumentDetail, DocumentType } from '../types/api'
import { amountToInput, parseAmount } from './format'
import { fromRows, type MetadataRow, toRows } from './metadata'

/** Estado del formulario: todo es texto mientras se edita. */
export interface FormValues {
  document_type: DocumentType
  title: string
  entity_name: string
  document_date: string
  subtotal: string
  tax_amount: string
  amount: string
  currency: string
  category: string
  summary: string
  metadata: MetadataRow[]
}

export type FieldName = Exclude<keyof FormValues, 'metadata'>
export type FormErrors = Partial<Record<FieldName, string>>

const TEXT_FIELDS = ['title', 'entity_name', 'document_date', 'category', 'summary'] as const
const MONEY_FIELDS = ['subtotal', 'tax_amount', 'amount'] as const

export const toFormValues = (document: DocumentDetail): FormValues => ({
  document_type: document.document_type ?? 'otro',
  title: document.title ?? '',
  entity_name: document.entity_name ?? '',
  document_date: document.document_date ?? '',
  subtotal: amountToInput(document.subtotal),
  tax_amount: amountToInput(document.tax_amount),
  amount: amountToInput(document.amount),
  currency: document.currency ?? '',
  category: document.category ?? '',
  summary: document.summary ?? '',
  metadata: toRows(document.extra_metadata),
})

export function validate(values: FormValues): FormErrors {
  const errors: FormErrors = {}
  for (const field of MONEY_FIELDS) {
    if (parseAmount(values[field]) === undefined) {
      errors[field] = 'Escribe un importe, por ejemplo 1210,50.'
    }
  }
  if (values.currency.trim() && !/^[a-z]{3}$/i.test(values.currency.trim())) {
    errors.currency = 'Usa tres letras, por ejemplo EUR.'
  }
  return errors
}

/** Solo lo que ha cambiado: así la API no toca lo que la persona no ha editado. */
export function getChanges(initial: FormValues, values: FormValues): DocumentChanges {
  const changes: DocumentChanges = {}
  if (values.document_type !== initial.document_type) changes.document_type = values.document_type
  for (const field of TEXT_FIELDS) {
    if (values[field].trim() !== initial[field].trim())
      changes[field] = values[field].trim() || null
  }
  for (const field of MONEY_FIELDS) {
    const amount = parseAmount(values[field])
    if (amount !== parseAmount(initial[field])) changes[field] = amount
  }
  const currency = values.currency.trim().toUpperCase()
  if (currency !== initial.currency) changes.currency = currency || null
  const metadata = fromRows(values.metadata)
  if (JSON.stringify(metadata) !== JSON.stringify(fromRows(initial.metadata))) {
    changes.extra_metadata = metadata
  }
  return changes
}

/** Suma que debería dar el total, o null si faltan datos. */
export function expectedTotal(values: FormValues): number | null {
  const subtotal = parseAmount(values.subtotal)
  const tax = parseAmount(values.tax_amount)
  if (subtotal == null || tax == null) return null
  const withholding = values.metadata.find((row) => row.key === 'withholding_amount')
  return subtotal + tax - Math.abs(parseAmount(withholding?.text ?? '') ?? 0)
}
