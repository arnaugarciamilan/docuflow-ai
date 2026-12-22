import type { IngestItem } from '../hooks/useIngest'
import { isFinished } from '../lib/format'
import { PipelineProgress } from './PipelineProgress'
import { StatusBadge } from './StatusBadge'
import { Button } from './ui'

interface IngestQueueProps {
  items: IngestItem[]
  onOpen: (id: string) => void
  onClear: () => void
}

/** Progreso de lo que se ha enviado en esta sesión, archivo a archivo. */
export function IngestQueue({ items, onOpen, onClear }: IngestQueueProps) {
  if (!items.length) return null
  const active = items.filter((item) => !isFinished(item.stage)).length

  return (
    <section aria-label="Documentos enviados" className="rounded-md border border-line bg-surface">
      <header className="flex items-center justify-between py-1.5 pr-2 pl-4">
        <h2 className="font-medium" aria-live="polite">
          {active ? `Procesando ${active} de ${items.length}` : 'Todo procesado'}
        </h2>
        {active < items.length && (
          <Button variant="ghost" onClick={onClear}>
            Quitar terminados
          </Button>
        )}
      </header>
      <ul className="max-h-64 divide-y divide-line overflow-y-auto border-t border-line">
        {items.map(({ key, name, stage, error, document }) => (
          <li
            key={key}
            className="grid items-center gap-x-4 gap-y-1 px-4 py-2 sm:grid-cols-[minmax(0,1fr)_19rem_9.5rem]"
          >
            <div className="min-w-0">
              {document ? (
                <button
                  type="button"
                  onClick={() => onOpen(document.id)}
                  className="block max-w-full truncate text-left font-medium hover:underline"
                >
                  {name}
                </button>
              ) : (
                <p className="truncate font-medium">{name}</p>
              )}
              {error && <p className="text-bad">{error}</p>}
            </div>
            <PipelineProgress stage={stage} />
            <div className="sm:justify-self-end">
              {document && stage === 'saved' && <StatusBadge status={document.status} />}
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
