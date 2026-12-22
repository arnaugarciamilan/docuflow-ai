import { TriangleAlert } from 'lucide-react'
import { type InputHTMLAttributes, type SubmitEvent, useEffect, useMemo, useState } from 'react'
import { formatDateTime, formatMoney, parseAmount, TYPE_LABELS } from '../lib/format'
import {
  expectedTotal,
  type FieldName,
  type FormErrors,
  getChanges,
  toFormValues,
  validate,
} from '../lib/reviewForm'
import type { DocumentDetail, DocumentType, DocumentUpdate } from '../types/api'
import { ConfidenceField } from './ConfidenceField'
import { MetadataEditor } from './MetadataEditor'
import { Button } from './ui'

interface ReviewFormProps {
  document: DocumentDetail
  saving: boolean
  onSave: (update: DocumentUpdate) => void
  onDirtyChange: (dirty: boolean) => void
}

export function ReviewForm({ document, saving, onSave, onDirtyChange }: ReviewFormProps) {
  const initial = useMemo(() => toFormValues(document), [document])
  const [values, setValues] = useState(initial)
  const [errors, setErrors] = useState<FormErrors>({})
  const changes = getChanges(initial, values)
  const dirty = Object.keys(changes).length > 0 || Object.keys(validate(values)).length > 0
  const verified = document.status === 'verified'

  useEffect(() => onDirtyChange(dirty), [dirty, onDirtyChange])

  const save = (approve: boolean) => {
    const found = validate(values)
    setErrors(found)
    const firstError = Object.keys(found)[0]
    if (firstError) {
      window.document.getElementById(`field-${firstError}`)?.focus()
      return
    }
    onSave({ approve, ...changes })
  }
  const submit = (event: SubmitEvent) => {
    event.preventDefault()
    save(true)
  }

  const setField = (name: FieldName, value: string) => {
    setValues((current) => ({ ...current, [name]: value }))
    setErrors((current) => ({ ...current, [name]: undefined }))
  }
  const fieldProps = (name: FieldName, label: string) => ({
    id: `field-${name}`,
    label,
    // Una confianza alta en un campo vacío confundiría más de lo que ayuda.
    confidence: initial[name] ? document.field_confidences[name] : undefined,
    edited: name in changes,
    error: errors[name],
  })
  const control = (name: FieldName) => ({
    id: `field-${name}`,
    value: values[name],
    'aria-invalid': Boolean(errors[name]),
    'aria-describedby': errors[name] ? `field-${name}-note` : undefined,
    onChange: (event: { target: { value: string } }) => setField(name, event.target.value),
  })
  const textField = (
    name: FieldName,
    label: string,
    props: InputHTMLAttributes<HTMLInputElement> = {},
  ) => (
    <ConfidenceField {...fieldProps(name, label)}>
      <input {...control(name)} {...props} className={`input ${props.className ?? ''}`} />
    </ConfidenceField>
  )
  const moneyField = (name: 'subtotal' | 'tax_amount' | 'amount', label: string, hint?: string) => (
    <ConfidenceField {...fieldProps(name, label)} hint={hint}>
      <input {...control(name)} inputMode="decimal" className="input text-right tabular-nums" />
    </ConfidenceField>
  )

  return (
    <form onSubmit={submit} noValidate className="flex min-h-0 flex-1 flex-col">
      <div className="min-h-0 flex-1 space-y-6 overflow-y-auto p-4 md:p-6">
        <Anomalies document={document} />

        <div className="space-y-4">
          {textField('title', 'Título')}
          <div className="grid gap-4 sm:grid-cols-2">
            <ConfidenceField {...fieldProps('document_type', 'Tipo de documento')}>
              <select {...control('document_type')} className="input">
                {(Object.keys(TYPE_LABELS) as DocumentType[]).map((type) => (
                  <option key={type} value={type}>
                    {TYPE_LABELS[type]}
                  </option>
                ))}
              </select>
            </ConfidenceField>
            {textField('document_date', 'Fecha', { type: 'date' })}
            {textField('entity_name', ENTITY_LABELS[values.document_type])}
            {textField('category', 'Categoría')}
          </div>
        </div>

        <fieldset>
          <legend className="mb-3 text-base font-semibold">Importes</legend>
          <div className="grid gap-4 sm:grid-cols-2">
            {moneyField('subtotal', 'Base imponible')}
            {moneyField('tax_amount', 'Impuestos')}
            {moneyField('amount', 'Total', totalHint(values))}
            {textField('currency', 'Divisa', { maxLength: 3, className: 'uppercase' })}
          </div>
        </fieldset>

        <ConfidenceField {...fieldProps('summary', 'Resumen')}>
          <textarea {...control('summary')} rows={3} className="input resize-y" />
        </ConfidenceField>

        <MetadataEditor
          rows={values.metadata}
          onChange={(metadata) => setValues((current) => ({ ...current, metadata }))}
        />
      </div>

      <footer className="flex flex-wrap items-center justify-end gap-2 border-t border-line bg-surface px-4 py-3 md:px-6">
        {verified ? (
          <>
            <p className="mr-auto text-muted">
              Verificado el {formatDateTime(document.verified_at ?? document.updated_at)}
            </p>
            <Button type="submit" variant="primary" busy={saving} disabled={!dirty}>
              Guardar cambios
            </Button>
          </>
        ) : (
          <>
            <Button disabled={!dirty || saving} onClick={() => save(false)}>
              Guardar sin aprobar
            </Button>
            <Button type="submit" variant="primary" busy={saving}>
              Aprobar y validar
            </Button>
          </>
        )}
      </footer>
    </form>
  )
}

const ENTITY_LABELS: Record<DocumentType, string> = {
  factura: 'Emisor',
  curriculum: 'Candidato',
  correo: 'Remitente',
  contrato: 'Parte principal',
  otro: 'Entidad',
}

/** Avisa mientras se edita. La comprobación que cuenta es la del servidor. */
function totalHint(values: ReturnType<typeof toFormValues>): string | undefined {
  const expected = expectedTotal(values)
  const amount = parseAmount(values.amount)
  if (values.document_type !== 'factura' || expected === null || amount == null) return undefined
  if (Math.round(Math.abs(expected - amount) * 100) <= 5) return undefined
  return `Base, impuestos y retención suman ${formatMoney(expected, null)}`
}

function Anomalies({ document }: { document: DocumentDetail }) {
  if (document.anomalies.length) {
    return (
      <section aria-label="Anomalías detectadas" className="flex gap-3 bg-warn-soft p-4 text-warn">
        <TriangleAlert className="mt-0.5 size-5 shrink-0" aria-hidden />
        <div>
          <h3 className="font-semibold">
            {document.anomalies.length === 1
              ? 'Hay 1 anomalía por revisar'
              : `Hay ${document.anomalies.length} anomalías por revisar`}
          </h3>
          <ul className="mt-1 list-disc space-y-1 pl-4 text-ink">
            {document.anomalies.map((anomaly) => (
              <li key={anomaly}>{anomaly}</li>
            ))}
          </ul>
        </div>
      </section>
    )
  }
  if (!document.resolved_anomalies.length) return null
  return (
    <details className="text-muted">
      <summary>Anomalías ya resueltas ({document.resolved_anomalies.length})</summary>
      <ul className="mt-1 list-disc space-y-1 pl-5">
        {document.resolved_anomalies.map((anomaly, index) => (
          // oxlint-disable-next-line react/no-array-index-key
          <li key={index}>{anomaly}</li>
        ))}
      </ul>
    </details>
  )
}
