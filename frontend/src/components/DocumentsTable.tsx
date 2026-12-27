import { ArrowDown, ArrowUp } from 'lucide-react'
import {
  confidenceTone,
  documentName,
  formatDate,
  formatMoney,
  formatPercent,
  isFinished,
  type Tone,
  TYPE_LABELS,
} from '../lib/format'
import type { DocumentListItem, SortField, SortOrder } from '../types/api'
import { PipelineProgress } from './PipelineProgress'
import { StatusBadge } from './StatusBadge'

const TONE_BAR: Record<Tone, string> = { ok: 'bg-ok', warn: 'bg-warn', bad: 'bg-bad' }

interface DocumentsTableProps {
  documents: DocumentListItem[]
  sort: SortField
  order: SortOrder
  onSort: (field: SortField) => void
  onOpen: (id: string) => void
}

export function DocumentsTable({ documents, sort, order, onSort, onOpen }: DocumentsTableProps) {
  const sortProps = { sort, order, onSort }
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left">
        <thead className="border-b border-line text-muted">
          <tr>
            <th scope="col" className="py-2 pl-4 font-medium">
              Documento
            </th>
            <th scope="col" className="hidden px-3 font-medium xl:table-cell">
              Tipo
            </th>
            <SortHeader field="document_date" className="hidden md:table-cell" {...sortProps}>
              Fecha
            </SortHeader>
            <SortHeader field="amount" align="right" {...sortProps}>
              Importe
            </SortHeader>
            <SortHeader field="confidence_score" className="hidden xl:table-cell" {...sortProps}>
              Confianza
            </SortHeader>
            <th scope="col" className="pr-4 pl-3 font-medium">
              Estado
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {documents.map((document) => (
            <Row key={document.id} document={document} onOpen={onOpen} />
          ))}
        </tbody>
      </table>
    </div>
  )
}

interface SortHeaderProps {
  field: SortField
  sort: SortField
  order: SortOrder
  onSort: (field: SortField) => void
  align?: 'left' | 'right'
  className?: string
  children: string
}

function SortHeader({
  field,
  sort,
  order,
  onSort,
  align = 'left',
  className = '',
  children,
}: SortHeaderProps) {
  const active = field === sort
  const Icon = order === 'asc' ? ArrowUp : ArrowDown
  return (
    <th
      scope="col"
      aria-sort={active ? (order === 'asc' ? 'ascending' : 'descending') : 'none'}
      className={`px-3 font-medium ${align === 'right' ? 'text-right' : ''} ${className}`}
    >
      <button
        type="button"
        onClick={() => onSort(field)}
        className={`inline-flex items-center gap-1 py-2 hover:text-ink ${active ? 'text-ink' : ''} ${align === 'right' ? 'flex-row-reverse' : ''}`}
      >
        {children}
        <Icon className={`size-3.5 ${active ? '' : 'invisible'}`} aria-hidden />
      </button>
    </th>
  )
}

function Row({ document, onOpen }: { document: DocumentListItem; onOpen: (id: string) => void }) {
  const { confidence_score: confidence } = document
  const [firstAnomaly, ...otherAnomalies] = document.anomalies
  const detail = document.error_message ?? firstAnomaly
  const subtitle = [document.entity_name, document.title && document.original_filename]
    .filter(Boolean)
    .join(', ')

  return (
    // El clic en la fila es una comodidad: con teclado se usa el botón del título.
    // oxlint-disable-next-line jsx-a11y/click-events-have-key-events
    <tr onClick={() => onOpen(document.id)} className="cursor-pointer align-top hover:bg-sunken">
      <td className="max-w-0 py-3 pl-4 sm:w-1/2">
        <button
          type="button"
          onClick={(event) => {
            event.stopPropagation()
            onOpen(document.id)
          }}
          className="block max-w-full truncate text-left font-medium"
        >
          {documentName(document)}
        </button>
        {subtitle && <p className="truncate text-muted">{subtitle}</p>}
        {detail && (
          <p className={`truncate ${document.status === 'failed' ? 'text-bad' : 'text-warn'}`}>
            {detail}
            {otherAnomalies.length > 0 && ` y ${otherAnomalies.length} más`}
          </p>
        )}
      </td>
      <td className="hidden px-3 py-3 whitespace-nowrap xl:table-cell">
        {document.document_type && TYPE_LABELS[document.document_type]}
      </td>
      <td className="hidden px-3 py-3 whitespace-nowrap tabular-nums md:table-cell">
        {formatDate(document.document_date)}
      </td>
      <td className="px-3 py-3 text-right font-medium whitespace-nowrap tabular-nums">
        {formatMoney(document.amount, document.currency)}
      </td>
      <td className="hidden px-3 py-3 xl:table-cell">
        {confidence !== null && (
          <span className="flex items-center gap-2 whitespace-nowrap tabular-nums">
            <span className="h-1.5 w-12 bg-line" aria-hidden>
              <span
                className={`block h-full ${TONE_BAR[confidenceTone(confidence)]}`}
                style={{ width: `${confidence * 100}%` }}
              />
            </span>
            {formatPercent(confidence)}
          </span>
        )}
      </td>
      <td className="py-3 pr-4 pl-3">
        {isFinished(document.pipeline_stage) ? (
          <StatusBadge status={document.status} />
        ) : (
          <PipelineProgress stage={document.pipeline_stage} stacked />
        )}
      </td>
    </tr>
  )
}
