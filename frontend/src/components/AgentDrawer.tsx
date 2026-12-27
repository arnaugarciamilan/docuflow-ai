import { useMutation } from '@tanstack/react-query'
import { MessageSquareText, SendHorizontal, SquarePen, X } from 'lucide-react'
import { type KeyboardEvent, lazy, Suspense, useEffect, useRef, useState } from 'react'
import { askAgent } from '../api/analytics'
import type { ToolCall } from '../types/api'
import { AgentSources } from './AgentSources'
import { Button, IconButton, Spinner } from './ui'

const AgentMarkdown = lazy(() => import('./AgentMarkdown'))

const SUGGESTIONS = [
  '¿Cuánto llevamos gastado en facturas este mes?',
  '¿Hay alguna factura duplicada o con errores?',
  'Resúmeme los perfiles de los currículums recibidos',
]
/** La API acepta 20 mensajes de historial: diez preguntas con su respuesta. */
const HISTORY_TURNS = 10
const MAX_MESSAGE = 2_000

interface Turn {
  id: string
  question: string
  answer?: string
  toolCalls?: ToolCall[]
  error?: string
}

export function AgentDrawer({ onOpenDocument }: { onOpenDocument: (id: string) => void }) {
  const [open, setOpen] = useState(false)
  const [turns, setTurns] = useState<Turn[]>([])
  const [text, setText] = useState('')
  const input = useRef<HTMLTextAreaElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const end = useRef<HTMLDivElement>(null)
  const { mutateAsync, isPending } = useMutation({
    mutationFn: ({ question, previous }: { question: string; previous: Turn[] }) =>
      askAgent(
        question,
        previous
          .filter((turn) => turn.answer)
          .slice(-HISTORY_TURNS)
          .flatMap((turn) => [
            { role: 'user' as const, content: turn.question },
            { role: 'assistant' as const, content: turn.answer!.slice(0, 8_000) },
          ]),
      ),
  })

  useEffect(() => {
    if (open) input.current?.focus()
  }, [open])
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: 'end' })
  }, [turns, open])

  const close = () => {
    setOpen(false)
    // El botón vuelve a mostrarse en el siguiente render.
    requestAnimationFrame(() => trigger.current?.focus())
  }

  const ask = async (value: string) => {
    const question = value.trim()
    if (!question || isPending) return
    const id = crypto.randomUUID()
    const finish = (result: Partial<Turn>) =>
      setTurns((current) => current.map((turn) => (turn.id === id ? { ...turn, ...result } : turn)))
    const previous = turns
    setText('')
    setTurns((current) => [...current.filter((turn) => !turn.error), { id, question }])
    try {
      const { answer, tool_calls: toolCalls } = await mutateAsync({ question, previous })
      finish({ answer, toolCalls })
    } catch (error) {
      finish({ error: error instanceof Error ? error.message : 'No se ha podido responder.' })
    }
  }

  const handleKey = (event: KeyboardEvent) => {
    // isComposing: Intro también confirma acentos y caracteres en algunos teclados.
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      void ask(text)
    }
  }

  if (!open) {
    return (
      <button
        ref={trigger}
        type="button"
        onClick={() => setOpen(true)}
        className="fixed right-5 bottom-5 z-10 flex items-center gap-2 rounded-full bg-accent px-5 py-3 font-medium text-accent-ink shadow-lg hover:brightness-110"
      >
        <MessageSquareText className="size-5" aria-hidden />
        Pregunta a tus datos
      </button>
    )
  }

  return (
    // oxlint-disable-next-line jsx-a11y/no-noninteractive-element-interactions
    <aside
      aria-label="Agente analítico"
      onKeyDown={(event) => event.key === 'Escape' && close()}
      className="agent-drawer fixed inset-y-0 right-0 z-10 flex w-full flex-col border-l border-line bg-surface shadow-2xl sm:w-[28rem]"
    >
      <header className="flex items-center gap-1 border-b border-line py-2 pr-2 pl-4">
        <h2 className="mr-auto text-base font-semibold">Pregunta a tus datos</h2>
        {turns.length > 0 && (
          <IconButton label="Nueva conversación" onClick={() => setTurns([])} disabled={isPending}>
            <SquarePen className="size-4" />
          </IconButton>
        )}
        <IconButton label="Cerrar agente" onClick={close}>
          <X className="size-5" />
        </IconButton>
      </header>

      <div className="min-h-0 flex-1 space-y-6 overflow-y-auto p-4" aria-live="polite">
        {turns.length === 0 && (
          <div className="space-y-4">
            <p className="text-muted">
              Consulta tus documentos con preguntas normales. Debajo de cada respuesta verás qué
              datos se han usado.
            </p>
            <ul className="space-y-2">
              {SUGGESTIONS.map((suggestion) => (
                <li key={suggestion}>
                  <button
                    type="button"
                    onClick={() => ask(suggestion)}
                    className="w-full rounded border border-line px-3 py-2 text-left hover:border-accent hover:bg-accent-soft"
                  >
                    {suggestion}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {turns.map((turn) => (
          <article key={turn.id} className="space-y-3">
            <p className="ml-10 w-fit justify-self-end rounded bg-accent-soft px-3 py-2 wrap-anywhere whitespace-pre-wrap">
              {turn.question}
            </p>
            {turn.answer !== undefined ? (
              <>
                <Suspense fallback={<p className="whitespace-pre-wrap">{turn.answer}</p>}>
                  <AgentMarkdown text={turn.answer} />
                </Suspense>
                <AgentSources calls={turn.toolCalls ?? []} onOpenDocument={onOpenDocument} />
              </>
            ) : turn.error ? (
              <div className="space-y-2">
                <p className="text-bad">{turn.error}</p>
                <Button onClick={() => ask(turn.question)}>Volver a preguntar</Button>
              </div>
            ) : (
              <p className="flex items-center gap-2 text-muted">
                <Spinner /> Consultando los documentos
              </p>
            )}
          </article>
        ))}
        <div ref={end} />
      </div>

      <form
        onSubmit={(event) => {
          event.preventDefault()
          void ask(text)
        }}
        className="flex items-end gap-2 border-t border-line p-3"
      >
        <textarea
          ref={input}
          aria-label="Pregunta"
          placeholder="Escribe tu pregunta"
          rows={2}
          maxLength={MAX_MESSAGE}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={handleKey}
          className="input resize-none"
        />
        <Button
          type="submit"
          variant="primary"
          aria-label="Enviar pregunta"
          disabled={!text.trim() || isPending}
          className="h-9"
        >
          <SendHorizontal className="size-4" aria-hidden />
        </Button>
      </form>
    </aside>
  )
}
