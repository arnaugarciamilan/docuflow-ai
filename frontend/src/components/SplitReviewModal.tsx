import { ChevronLeft, ChevronRight, RotateCw, Trash2, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  useDeleteDocument,
  useDocument,
  useRetryDocument,
  useUpdateDocument,
} from '../hooks/useDocuments'
import { documentName, formatPercent, formatSeconds, isFinished } from '../lib/format'
import type { DocumentDetail, DocumentListItem, DocumentUpdate } from '../types/api'
import { DocumentPreview } from './DocumentPreview'
import { PipelineProgress } from './PipelineProgress'
import { ReviewForm } from './ReviewForm'
import { StatusBadge } from './StatusBadge'
import { useToast } from './Toaster'
import { Button, IconButton, Spinner } from './ui'

interface SplitReviewModalProps {
  documentId: string
  /** Documentos visibles en la tabla, para moverse entre ellos. */
  siblings: DocumentListItem[]
  onSelect: (id: string | null) => void
  onDeleted: (id: string) => void
}

export function SplitReviewModal({
  documentId,
  siblings,
  onSelect,
  onDeleted,
}: SplitReviewModalProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  const { data: document, error, refetch } = useDocument(documentId)
  const update = useUpdateDocument(documentId)
  const notify = useToast()
  const [dirty, setDirty] = useState(false)
  // Destino pendiente de confirmar cuando hay cambios sin guardar. null es cerrar.
  const [pending, setPending] = useState<{ target: string | null }>()
  const [pane, setPane] = useState<'original' | 'data'>('data')

  useEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => element?.close()
  }, [])

  const go = useCallback(
    (target: string | null) => {
      setDirty(false)
      setPending(undefined)
      onSelect(target)
    },
    [onSelect],
  )
  const leave = (target: string | null) => (dirty ? setPending({ target }) : go(target))

  const index = siblings.findIndex((item) => item.id === documentId)
  const previous = index > 0 ? siblings[index - 1] : undefined
  const next = index >= 0 ? siblings[index + 1] : undefined

  const save = (body: DocumentUpdate) => {
    // Se calcula antes de guardar: la lista cambia al refrescarse.
    const following = [...siblings.slice(index + 1), ...siblings.slice(0, Math.max(index, 0))].find(
      (item) => item.status === 'needs_review',
    )
    const wasVerified = document?.status === 'verified'
    update.mutate(body, {
      onSuccess: (saved) => {
        setDirty(false)
        if (!body.approve) {
          notify(
            saved.needs_review
              ? 'Cambios guardados. Quedan anomalías por revisar.'
              : 'Cambios guardados. Ya no hay anomalías.',
          )
        } else if (wasVerified) {
          notify('Cambios guardados.')
        } else {
          notify(
            following
              ? 'Documento aprobado. Pasas al siguiente por revisar.'
              : 'Documento aprobado.',
          )
          go(following?.id ?? null)
        }
      },
      onError: (cause) => notify(cause.message, 'bad'),
    })
  }

  return (
    <dialog
      ref={dialog}
      aria-label={document ? documentName(document) : 'Documento'}
      onCancel={(event) => {
        event.preventDefault()
        leave(null)
      }}
      className="m-0 h-dvh max-h-none w-screen max-w-none flex-col bg-surface text-ink open:flex"
    >
      <header className="flex items-center gap-2 border-b border-line px-3 py-2 md:px-4">
        <IconButton label="Cerrar" onClick={() => leave(null)}>
          <X className="size-5" />
        </IconButton>
        <h2 className="min-w-0 truncate text-base font-semibold">
          {document && documentName(document)}
        </h2>
        {document && isFinished(document.pipeline_stage) && (
          <span className="hidden sm:inline">
            <StatusBadge status={document.status} />
          </span>
        )}
        {document?.confidence_score != null && (
          <span className="hidden whitespace-nowrap text-muted lg:inline">
            Confianza global {formatPercent(document.confidence_score)}
            {document.processing_ms !== null &&
              `, procesado en ${formatSeconds(document.processing_ms)}`}
          </span>
        )}
        <span className="flex-1" />
        {document && isFinished(document.pipeline_stage) && (
          <DeleteButton
            key={document.id}
            id={document.id}
            onDeleted={() => onDeleted(document.id)}
          />
        )}
        <IconButton
          label="Documento anterior"
          disabled={!previous}
          onClick={() => previous && leave(previous.id)}
        >
          <ChevronLeft className="size-5" />
        </IconButton>
        <IconButton
          label="Documento siguiente"
          disabled={!next}
          onClick={() => next && leave(next.id)}
        >
          <ChevronRight className="size-5" />
        </IconButton>
      </header>

      {pending && (
        <div
          role="alert"
          className="flex flex-wrap items-center gap-2 border-b border-line bg-warn-soft px-4 py-2"
        >
          <p className="mr-auto font-medium text-warn">Tienes cambios sin guardar.</p>
          <Button onClick={() => setPending(undefined)}>Seguir editando</Button>
          <Button variant="danger" onClick={() => go(pending.target)}>
            Descartar cambios
          </Button>
        </div>
      )}

      {!document ? (
        <div className="m-auto flex flex-col items-center gap-3 p-6 text-center text-muted">
          {error ? (
            <>
              <p>{error.message}</p>
              <Button onClick={() => refetch()}>Reintentar</Button>
            </>
          ) : (
            <Spinner />
          )}
        </div>
      ) : (
        <>
          <div className="flex border-b border-line lg:hidden">
            <PaneButton active={pane === 'data'} onClick={() => setPane('data')}>
              Datos
            </PaneButton>
            <PaneButton active={pane === 'original'} onClick={() => setPane('original')}>
              Original
            </PaneButton>
          </div>
          <div className="grid min-h-0 flex-1 grid-rows-1 lg:grid-cols-2">
            <section
              aria-label="Documento original"
              className={`min-h-0 min-w-0 flex-col border-line bg-canvas lg:flex lg:border-r ${pane === 'original' ? 'flex' : 'hidden'}`}
            >
              <DocumentPreview key={document.id} document={document} />
            </section>
            <section
              aria-label="Datos extraídos"
              className={`min-h-0 min-w-0 flex-col lg:flex ${pane === 'data' ? 'flex' : 'hidden'}`}
            >
              {document.pipeline_stage === 'saved' ? (
                <ReviewForm
                  // Otra versión del documento reinicia el formulario con los datos nuevos.
                  key={`${document.id}-${document.updated_at}`}
                  document={document}
                  saving={update.isPending}
                  onSave={save}
                  onDirtyChange={setDirty}
                />
              ) : (
                <Unfinished document={document} />
              )}
            </section>
          </div>
        </>
      )}
    </dialog>
  )
}

function PaneButton({
  active,
  onClick,
  children,
}: {
  active: boolean
  onClick: () => void
  children: string
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className="flex-1 border-b-2 border-transparent py-2 font-medium text-muted aria-pressed:border-accent aria-pressed:text-ink"
    >
      {children}
    </button>
  )
}

/** Documento en proceso o con error: todavía no hay datos que revisar. */
function Unfinished({ document }: { document: DocumentDetail }) {
  const retry = useRetryDocument(document.id)
  const notify = useToast()
  const failed = document.pipeline_stage === 'failed'
  return (
    <div className="m-auto flex max-w-md flex-col items-center gap-4 p-6 text-center">
      <PipelineProgress stage={document.pipeline_stage} />
      <p className={failed ? '' : 'text-muted'}>
        {failed ? document.error_message : 'Los datos aparecerán aquí al terminar.'}
      </p>
      {failed && (
        <Button
          variant="primary"
          busy={retry.isPending}
          onClick={() =>
            retry.mutate(undefined, { onError: (cause) => notify(cause.message, 'bad') })
          }
        >
          <RotateCw className="size-4" aria-hidden />
          Volver a procesar
        </Button>
      )}
    </div>
  )
}

/** Pide confirmación en el propio botón, porque el borrado no se puede deshacer. */
function DeleteButton({ id, onDeleted }: { id: string; onDeleted: () => void }) {
  const [confirming, setConfirming] = useState(false)
  const remove = useDeleteDocument(id)
  const notify = useToast()

  if (!confirming) {
    return (
      <IconButton label="Eliminar documento" onClick={() => setConfirming(true)}>
        <Trash2 className="size-4" />
      </IconButton>
    )
  }
  return (
    <span className="flex items-center gap-1">
      <Button
        variant="danger"
        busy={remove.isPending}
        onClick={() =>
          remove.mutate(undefined, {
            onSuccess: () => {
              notify('Documento eliminado.')
              onDeleted()
            },
            onError: (cause) => notify(cause.message, 'bad'),
          })
        }
      >
        Eliminar para siempre
      </Button>
      <Button variant="ghost" onClick={() => setConfirming(false)}>
        Cancelar
      </Button>
    </span>
  )
}
