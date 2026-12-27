import { ChevronLeft, ChevronRight, Download, Search } from 'lucide-react'
import { useCallback, useState } from 'react'
import { exportUrl } from '../api/documents'
import { useDebouncedValue } from '../hooks/useDebouncedValue'
import { useDocumentList } from '../hooks/useDocuments'
import type { useIngest } from '../hooks/useIngest'
import { useSelectedDocument } from '../hooks/useSelectedDocument'
import { STATUS_LABELS, TYPE_LABELS } from '../lib/format'
import type { DocumentFilters, SortField, SortOrder } from '../types/api'
import { DocumentsTable } from './DocumentsTable'
import { IngestQueue } from './IngestQueue'
import { SplitReviewModal } from './SplitReviewModal'
import { Button, buttonClass, IconButton, Spinner } from './ui'
import { UploadDropzone } from './UploadDropzone'

const PAGE_SIZE = 20
const NO_FILTERS: DocumentFilters = { search: '', document_type: '', status: '' }

interface DocumentsViewProps {
  /** Vive en App para que la cola no se pierda al cambiar de pestaña. */
  ingest: ReturnType<typeof useIngest>
}

export function DocumentsView({ ingest }: DocumentsViewProps) {
  const [filters, setFilters] = useState(NO_FILTERS)
  const [page, setPage] = useState(1)
  const [sort, setSort] = useState<{ field: SortField; order: SortOrder }>({
    field: 'created_at',
    order: 'desc',
  })
  const [selectedId, select] = useSelectedDocument()
  const { forget } = ingest

  const search = useDebouncedValue(filters.search.trim())
  const applied = { ...filters, search }
  const { data, error, isPending, refetch } = useDocumentList({
    ...applied,
    page,
    page_size: PAGE_SIZE,
    sort: sort.field,
    order: sort.order,
  })

  const changeFilter = (change: Partial<DocumentFilters>) => {
    setFilters((current) => ({ ...current, ...change }))
    setPage(1)
  }
  const changeSort = (field: SortField) => {
    setSort((current) => ({
      field,
      order: current.field === field && current.order === 'desc' ? 'asc' : 'desc',
    }))
    setPage(1)
  }
  const handleDeleted = useCallback(
    (id: string) => {
      forget(id)
      select(null)
    },
    [forget, select],
  )

  const documents = data?.items ?? []
  const total = data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const filtered = Boolean(applied.search || applied.document_type || applied.status)
  // Al borrar la última fila de la última página, se retrocede.
  if (data && page > pages) setPage(pages)

  return (
    <div className="mx-auto max-w-7xl space-y-5 p-4 pb-24 md:p-8 md:pb-24">
      <h1 className="text-2xl font-semibold tracking-tight">Documentos</h1>

      <UploadDropzone onFiles={ingest.addFiles} onText={ingest.addText} />
      <IngestQueue items={ingest.items} onOpen={select} onClear={ingest.clearFinished} />

      <section aria-label="Archivo" className="rounded-md border border-line bg-surface">
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <div className="relative min-w-0 flex-1 basis-60">
            <Search
              className="pointer-events-none absolute top-2 left-2.5 size-4 text-muted"
              aria-hidden
            />
            <input
              type="search"
              aria-label="Buscar documentos"
              placeholder="Buscar por título, entidad o número de factura"
              value={filters.search}
              onChange={(event) => changeFilter({ search: event.target.value })}
              className="input pl-8"
            />
          </div>
          <FilterSelect
            label="Tipo"
            all="Todos los tipos"
            options={TYPE_LABELS}
            value={filters.document_type}
            onChange={(value) => changeFilter({ document_type: value })}
          />
          <FilterSelect
            label="Estado"
            all="Todos los estados"
            options={STATUS_LABELS}
            value={filters.status}
            onChange={(value) => changeFilter({ status: value })}
          />
          {total > 0 && (
            <div className="flex gap-2">
              {(['xlsx', 'csv'] as const).map((format) => (
                <a
                  key={format}
                  href={exportUrl(applied, format)}
                  download
                  className={buttonClass('secondary')}
                >
                  <Download className="size-4" aria-hidden />
                  {format === 'xlsx' ? 'Excel' : 'CSV'}
                </a>
              ))}
            </div>
          )}
        </div>

        {error ? (
          <Message title="No se han podido cargar los documentos" detail={error.message}>
            <Button onClick={() => refetch()}>Reintentar</Button>
          </Message>
        ) : isPending ? (
          <div className="flex items-center justify-center gap-2 p-12 text-muted">
            <Spinner /> Cargando documentos
          </div>
        ) : documents.length ? (
          <DocumentsTable
            documents={documents}
            sort={sort.field}
            order={sort.order}
            onSort={changeSort}
            onOpen={select}
          />
        ) : filtered ? (
          <Message
            title="Ningún documento coincide"
            detail="Prueba con otras palabras o quita algún filtro."
          >
            <Button onClick={() => changeFilter(NO_FILTERS)}>Quitar filtros</Button>
          </Message>
        ) : (
          <Message
            title="Todavía no hay documentos"
            detail="Sube el primero arriba: en unos segundos verás aquí sus datos."
          />
        )}

        {total > 0 && (
          <footer className="flex items-center justify-between border-t border-line py-2 pr-2 pl-4 text-muted">
            <p>{total === 1 ? '1 documento' : `${total} documentos`}</p>
            {pages > 1 && (
              <div className="flex items-center gap-1">
                <IconButton
                  label="Página anterior"
                  disabled={page === 1}
                  onClick={() => setPage(page - 1)}
                >
                  <ChevronLeft className="size-4" />
                </IconButton>
                <span className="tabular-nums">
                  Página {page} de {pages}
                </span>
                <IconButton
                  label="Página siguiente"
                  disabled={page === pages}
                  onClick={() => setPage(page + 1)}
                >
                  <ChevronRight className="size-4" />
                </IconButton>
              </div>
            )}
          </footer>
        )}
      </section>

      {selectedId && (
        <SplitReviewModal
          documentId={selectedId}
          siblings={documents}
          onSelect={select}
          onDeleted={handleDeleted}
        />
      )}
    </div>
  )
}

interface FilterSelectProps<T extends string> {
  label: string
  all: string
  options: Record<T, string>
  value: T | ''
  onChange: (value: T | '') => void
}

function FilterSelect<T extends string>({
  label,
  all,
  options,
  value,
  onChange,
}: FilterSelectProps<T>) {
  return (
    <select
      aria-label={label}
      value={value}
      onChange={(event) => onChange(event.target.value as T | '')}
      className="input w-auto"
    >
      <option value="">{all}</option>
      {Object.entries<string>(options).map(([key, text]) => (
        <option key={key} value={key}>
          {text}
        </option>
      ))}
    </select>
  )
}

function Message({
  title,
  detail,
  children,
}: {
  title: string
  detail: string
  children?: React.ReactNode
}) {
  return (
    <div className="flex flex-col items-center gap-3 px-4 py-12 text-center">
      <div>
        <p className="font-medium">{title}</p>
        <p className="text-muted">{detail}</p>
      </div>
      {children}
    </div>
  )
}
