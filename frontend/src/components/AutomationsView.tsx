import { FlaskConical, Pencil, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useDeleteRule, useRules, useTestRule, useToggleRule } from '../hooks/useAutomations'
import { formatDateTime } from '../lib/format'
import { describeCondition } from '../lib/rules'
import type { Rule } from '../types/api'
import { AutomationLogs } from './AutomationLogs'
import { RuleForm } from './RuleForm'
import { useToast } from './Toaster'
import { Button, IconButton, Spinner } from './ui'

export function AutomationsView({ onOpenDocument }: { onOpenDocument: (id: string) => void }) {
  const { data: rules, error, refetch } = useRules()
  const [editing, setEditing] = useState<{ rule?: Rule }>()
  const createButton = (
    <Button variant="primary" onClick={() => setEditing({})}>
      <Plus className="size-4" aria-hidden />
      Nueva regla
    </Button>
  )

  return (
    <div className="mx-auto max-w-7xl space-y-5 p-4 pb-24 md:p-8 md:pb-24">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold tracking-tight">Automatizaciones</h1>
        {rules && rules.length > 0 && createButton}
      </header>

      <section aria-label="Reglas" className="rounded-md border border-line bg-surface">
        {rules?.length ? (
          <ul className="divide-y divide-line">
            {rules.map((rule) => (
              <RuleRow key={rule.id} rule={rule} onEdit={() => setEditing({ rule })} />
            ))}
          </ul>
        ) : (
          <div className="flex flex-col items-center gap-3 px-4 py-12 text-center">
            {rules ? (
              <>
                <div>
                  <p className="font-medium">Todavía no hay reglas</p>
                  <p className="max-w-lg text-muted">
                    Crea una para avisar a otra aplicación cuando entre un documento que te
                    interese. Por ejemplo, una factura de más de 1.000 €.
                  </p>
                </div>
                {createButton}
              </>
            ) : error ? (
              <>
                <p>{error.message}</p>
                <Button onClick={() => refetch()}>Reintentar</Button>
              </>
            ) : (
              <Spinner />
            )}
          </div>
        )}
      </section>

      <AutomationLogs onOpenDocument={onOpenDocument} />
      {editing && <RuleForm rule={editing.rule} onClose={() => setEditing(undefined)} />}
    </div>
  )
}

function RuleRow({ rule, onEdit }: { rule: Rule; onEdit: () => void }) {
  const toggle = useToggleRule(rule.id)
  const test = useTestRule(rule.id)
  const remove = useDeleteRule(rule.id)
  const [confirming, setConfirming] = useState(false)
  const notify = useToast()
  const onError = (error: Error) => notify(error.message, 'bad')
  const active = toggle.isPending ? toggle.variables : rule.is_active

  return (
    <li className="flex flex-wrap items-start gap-x-4 gap-y-3 p-4">
      <button
        type="button"
        role="switch"
        aria-checked={active}
        aria-label={`Regla ${rule.name} activa`}
        disabled={toggle.isPending}
        onClick={() => toggle.mutate(!rule.is_active, { onError })}
        className="mt-0.5 flex h-5 w-9 shrink-0 items-center rounded-full bg-field p-0.5 aria-checked:justify-end aria-checked:bg-accent"
      >
        <span className="size-4 rounded-full bg-surface" />
      </button>
      <div className={`min-w-0 flex-1 basis-60 space-y-1 ${active ? '' : 'text-muted'}`}>
        <h2 className="font-semibold">{rule.name}</h2>
        <p>
          <span className="font-medium">Si </span>
          {rule.conditions.map(describeCondition).join(rule.match_mode === 'all' ? ' y ' : ' o ')}
        </p>
        <p className="wrap-anywhere">
          <span className="font-medium">Entonces </span>
          {rule.action_type === 'webhook' ? `enviar a ${rule.webhook_url}` : 'prueba interna'}
        </p>
        <p className="text-muted">
          {rule.last_triggered_at
            ? `Última ejecución: ${formatDateTime(rule.last_triggered_at)}`
            : 'Aún no se ha ejecutado'}
        </p>
      </div>
      {confirming ? (
        <div className="flex gap-1">
          <Button
            variant="danger"
            busy={remove.isPending}
            onClick={() =>
              remove.mutate(undefined, { onSuccess: () => notify('Regla eliminada.'), onError })
            }
          >
            Eliminar regla
          </Button>
          <Button variant="ghost" onClick={() => setConfirming(false)}>
            Cancelar
          </Button>
        </div>
      ) : (
        <div className="flex items-center gap-1">
          <Button
            busy={test.isPending}
            onClick={() =>
              test.mutate(undefined, {
                onSuccess: (log) =>
                  log.success
                    ? notify('Prueba enviada. El destino ha respondido bien.')
                    : notify(
                        log.error_message ?? `El destino ha respondido ${log.status_code}.`,
                        'bad',
                      ),
                onError,
              })
            }
          >
            {!test.isPending && <FlaskConical className="size-4" aria-hidden />}
            Probar
          </Button>
          <IconButton label={`Editar ${rule.name}`} onClick={onEdit}>
            <Pencil className="size-4" />
          </IconButton>
          <IconButton label={`Eliminar ${rule.name}`} onClick={() => setConfirming(true)}>
            <Trash2 className="size-4" />
          </IconButton>
        </div>
      )}
    </li>
  )
}
