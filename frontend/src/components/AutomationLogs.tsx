import { CircleCheck, CircleX } from 'lucide-react'
import { useState } from 'react'
import { useLogs } from '../hooks/useAutomations'
import { formatDateTime } from '../lib/format'
import type { AutomationLog } from '../types/api'
import { JsonBlock } from './AgentSources'
import { Button } from './ui'

const PAGE = 25
const MAX = 100

export function AutomationLogs({ onOpenDocument }: { onOpenDocument: (id: string) => void }) {
  const [limit, setLimit] = useState(PAGE)
  const { data, error } = useLogs(limit)

  return (
    <section aria-label="Ejecuciones" className="rounded-md border border-line bg-surface">
      <header className="flex items-baseline justify-between gap-4 border-b border-line px-4 py-3">
        <h2 className="text-base font-semibold">Ejecuciones</h2>
        {data && data.total > 0 && <p className="text-muted">{data.total} en total</p>}
      </header>
      {error && !data ? (
        <p className="px-4 py-8 text-center text-muted">{error.message}</p>
      ) : !data?.items.length ? (
        <p className="px-4 py-8 text-center text-muted">
          Cuando se dispare una regla, aquí verás qué se envió y qué respondió el destino.
        </p>
      ) : (
        <ul className="divide-y divide-line">
          {data.items.map((log) => (
            <LogRow key={log.id} log={log} onOpenDocument={onOpenDocument} />
          ))}
        </ul>
      )}
      {data && data.total > data.items.length && limit < MAX && (
        <div className="border-t border-line p-2 text-center">
          <Button variant="ghost" onClick={() => setLimit(Math.min(limit + PAGE, MAX))}>
            Ver más
          </Button>
        </div>
      )}
    </section>
  )
}

function LogRow({
  log,
  onOpenDocument,
}: {
  log: AutomationLog
  onOpenDocument: (id: string) => void
}) {
  const isTest = log.payload.event === 'rule.test'
  const Icon = log.success ? CircleCheck : CircleX
  return (
    <li>
      <details className="group">
        <summary className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2.5 hover:bg-sunken">
          <span
            className={`flex w-24 items-center gap-1.5 font-medium tabular-nums ${log.success ? 'text-ok' : 'text-bad'}`}
          >
            <Icon className="size-4 shrink-0" aria-hidden />
            {log.status_code ? `HTTP ${log.status_code}` : 'Sin envío'}
          </span>
          <span className="min-w-0 flex-1 basis-56 truncate">
            <span className="font-medium">{log.rule_name}</span>
            <span className="text-muted">
              {isTest ? ', prueba manual' : log.document_title && `, ${log.document_title}`}
            </span>
          </span>
          <time dateTime={log.created_at} className="text-muted tabular-nums">
            {formatDateTime(log.created_at)}
          </time>
        </summary>
        <div className="space-y-3 border-t border-line bg-canvas px-4 py-3">
          {log.error_message && <p className="text-bad">{log.error_message}</p>}
          <p className="wrap-anywhere text-muted">
            POST a {log.target_url}
            {log.duration_ms !== null && ` en ${log.duration_ms} ms`}
          </p>
          {log.document_id && (
            <Button onClick={() => onOpenDocument(log.document_id!)}>Abrir documento</Button>
          )}
          <div className="grid gap-3 lg:grid-cols-2">
            <div className="min-w-0">
              <h3 className="font-medium">Datos enviados</h3>
              <JsonBlock value={log.payload} />
            </div>
            <div className="min-w-0">
              <h3 className="font-medium">Respuesta</h3>
              {log.response_excerpt ? (
                <pre className="mt-2 max-h-72 overflow-auto rounded bg-sunken p-3 font-mono text-xs wrap-anywhere whitespace-pre-wrap">
                  {log.response_excerpt}
                </pre>
              ) : (
                <p className="mt-2 text-muted">El destino no ha devuelto contenido.</p>
              )}
            </div>
          </div>
        </div>
      </details>
    </li>
  )
}
