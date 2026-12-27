import { Database } from 'lucide-react'
import { STATUS_LABELS, TYPE_LABELS } from '../lib/format'
import type { ToolCall } from '../types/api'

const TOOL_LABELS: Record<string, string> = {
  get_financial_summary: 'Resumen de facturas',
  search_documents: 'Búsqueda de documentos',
  get_pending_reviews: 'Pendientes de revisión',
}

const ARGUMENT_LABELS: Record<string, string> = {
  date_from: 'desde',
  date_to: 'hasta',
  category: 'categoría',
  entity_name: 'entidad',
  query: 'texto',
  document_type: 'tipo',
  status: 'estado',
  min_amount: 'importe mínimo',
  max_amount: 'importe máximo',
}

const VALUE_LABELS: Record<string, string> = { ...TYPE_LABELS, ...STATUS_LABELS }

function describeArguments(args: Record<string, unknown>): string {
  return Object.entries(args)
    .filter(([key, value]) => key in ARGUMENT_LABELS && value !== null && value !== '')
    .map(([key, value]) => {
      const text = String(value)
      return `${ARGUMENT_LABELS[key]} ${VALUE_LABELS[text] ?? text}`
    })
    .join(', ')
}

interface SourceDocument {
  id: string
  title: string
}

function documentsIn(calls: ToolCall[]): SourceDocument[] {
  const found = new Map<string, SourceDocument>()
  for (const { result } of calls) {
    if (!Array.isArray(result.documents)) continue
    for (const { id, title } of result.documents as { id: string; title?: string }[]) {
      found.set(id, { id, title: title ?? 'Sin título' })
    }
  }
  return [...found.values()]
}

interface AgentSourcesProps {
  calls: ToolCall[]
  onOpenDocument: (id: string) => void
}

/** De dónde sale la respuesta: consultas ejecutadas, documentos y datos en bruto. */
export function AgentSources({ calls, onOpenDocument }: AgentSourcesProps) {
  if (!calls.length) {
    return <p className="text-xs text-muted">Respuesta sin consultar los documentos.</p>
  }
  const documents = documentsIn(calls)
  return (
    <details className="rounded border border-line text-muted">
      <summary className="px-3 py-1.5">
        <Database className="mr-1.5 inline size-3.5" aria-hidden />
        {calls.length === 1 ? '1 consulta' : `${calls.length} consultas`} a la base de datos
      </summary>
      <div className="space-y-3 border-t border-line p-3">
        <ul className="space-y-1">
          {calls.map((call, index) => (
            // oxlint-disable-next-line react/no-array-index-key
            <li key={index}>
              <span className="font-medium text-ink">{TOOL_LABELS[call.name] ?? call.name}</span>
              {describeArguments(call.arguments) && `: ${describeArguments(call.arguments)}`}
              {'error' in call.result && <span className="text-bad"> (no se pudo ejecutar)</span>}
            </li>
          ))}
        </ul>
        {documents.length > 0 && (
          <ul aria-label="Documentos consultados" className="max-h-40 space-y-1 overflow-y-auto">
            {documents.map(({ id, title }) => (
              <li key={id}>
                <button
                  type="button"
                  onClick={() => onOpenDocument(id)}
                  className="text-left text-accent underline underline-offset-2"
                >
                  {title}
                </button>
              </li>
            ))}
          </ul>
        )}
        <details>
          <summary>Datos en bruto</summary>
          <JsonBlock value={calls.map(({ name, result }) => ({ name, result }))} />
        </details>
      </div>
    </details>
  )
}

export function JsonBlock({ value }: { value: unknown }) {
  return (
    // oxlint-disable-next-line jsx-a11y/no-noninteractive-tabindex
    <pre
      tabIndex={0}
      className="mt-2 max-h-72 overflow-auto rounded bg-sunken p-3 font-mono text-xs text-ink"
    >
      {JSON.stringify(value, null, 2)}
    </pre>
  )
}
