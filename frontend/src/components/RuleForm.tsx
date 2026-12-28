import { Plus, X } from 'lucide-react'
import { type ReactNode, type SubmitEvent, useEffect, useId, useRef, useState } from 'react'
import { useSaveRule } from '../hooks/useAutomations'
import { useHealth } from '../hooks/useDocuments'
import { TYPE_LABELS } from '../lib/format'
import {
  type DraftCondition,
  newCondition,
  OPERATOR_LABELS,
  operatorsFor,
  RULE_FIELDS,
  type RuleDraft,
  toDraft,
  toRuleInput,
  validateDraft,
} from '../lib/rules'
import type { Rule, RuleField, RuleOperator } from '../types/api'
import { useToast } from './Toaster'
import { Button, IconButton } from './ui'

const MAX_CONDITIONS = 10

/** Se lee como una frase: si se cumplen estas condiciones, entonces haz esto. */
export function RuleForm({ rule, onClose }: { rule?: Rule; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const demo = useHealth().data?.demo ?? false
  const [draft, setDraft] = useState(() => toDraft(rule, demo))
  const [errors, setErrors] = useState<Record<string, string>>({})
  const save = useSaveRule(rule?.id)
  const notify = useToast()
  const title = rule ? 'Editar regla' : 'Nueva regla'

  useEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => element?.close()
  }, [])

  const change = (update: Partial<RuleDraft>) => setDraft((current) => ({ ...current, ...update }))
  const changeCondition = (id: string, update: Partial<DraftCondition>) =>
    change({
      conditions: draft.conditions.map((item) => (item.id === id ? { ...item, ...update } : item)),
    })

  const submit = (event: SubmitEvent) => {
    event.preventDefault()
    const found = validateDraft(draft)
    setErrors(found)
    if (Object.keys(found).length) return
    save.mutate(toRuleInput(draft, rule), {
      onSuccess: () => {
        notify(rule ? 'Regla actualizada.' : 'Regla creada. Se aplicará a los próximos documentos.')
        onClose()
      },
      onError: (error) => setErrors({ form: error.message }),
    })
  }

  return (
    <dialog
      ref={dialog}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      className="m-auto max-h-[calc(100dvh-2rem)] w-[calc(100vw-2rem)] max-w-2xl rounded-md border border-line bg-surface text-ink shadow-2xl"
    >
      <form onSubmit={submit} noValidate className="space-y-6 p-5 md:p-6">
        <header className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">{title}</h2>
          <IconButton label="Cerrar" onClick={onClose}>
            <X className="size-5" />
          </IconButton>
        </header>

        <Field label="Nombre" error={errors.name}>
          {(props) => (
            <input
              {...props}
              value={draft.name}
              maxLength={120}
              placeholder="Avisar de facturas altas"
              onChange={(event) => change({ name: event.target.value })}
              className="input"
            />
          )}
        </Field>

        <fieldset className="space-y-2">
          <legend className="mb-2 flex flex-wrap items-center gap-2 font-medium">
            Si se
            <select
              aria-label="Cómo se combinan las condiciones"
              value={draft.match_mode}
              onChange={(event) =>
                change({ match_mode: event.target.value as RuleDraft['match_mode'] })
              }
              className="input w-auto"
            >
              <option value="all">cumplen todas</option>
              <option value="any">cumple alguna</option>
            </select>
            de estas condiciones
          </legend>
          {draft.conditions.map((condition) => (
            <ConditionRow
              key={condition.id}
              condition={condition}
              error={errors[condition.id]}
              onChange={(update) => changeCondition(condition.id, update)}
              onRemove={
                draft.conditions.length > 1
                  ? () =>
                      change({
                        conditions: draft.conditions.filter((item) => item.id !== condition.id),
                      })
                  : undefined
              }
            />
          ))}
          {draft.conditions.length < MAX_CONDITIONS && (
            <Button
              variant="ghost"
              onClick={() => change({ conditions: [...draft.conditions, newCondition('amount')] })}
            >
              <Plus className="size-4" aria-hidden />
              Añadir condición
            </Button>
          )}
        </fieldset>

        <fieldset className="space-y-3">
          <legend className="mb-2 font-medium">Entonces</legend>
          <select
            aria-label="Acción"
            value={draft.action_type}
            onChange={(event) =>
              change({ action_type: event.target.value as RuleDraft['action_type'] })
            }
            className="input"
          >
            <option value="webhook" disabled={demo}>
              Enviar los datos a un webhook{demo && ' (no disponible en la demo)'}
            </option>
            <option value="internal_test">Hacer una prueba interna, sin salir a internet</option>
          </select>
          {draft.action_type === 'webhook' && (
            <Field
              label="URL del webhook"
              error={errors.webhook_url}
              hint="Recibirá un POST con los datos del documento en JSON. Si el documento necesita revisión, se envía al resolverla."
            >
              {(props) => (
                <input
                  {...props}
                  type="url"
                  value={draft.webhook_url}
                  placeholder="https://"
                  onChange={(event) => change({ webhook_url: event.target.value })}
                  className="input"
                />
              )}
            </Field>
          )}
        </fieldset>

        {errors.form && (
          <p role="alert" className="text-bad">
            {errors.form}
          </p>
        )}
        <footer className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancelar</Button>
          <Button type="submit" variant="primary" busy={save.isPending}>
            {rule ? 'Guardar regla' : 'Crear regla'}
          </Button>
        </footer>
      </form>
    </dialog>
  )
}

interface ControlProps {
  id: string
  'aria-invalid': boolean
  'aria-describedby'?: string
}

function Field({
  label,
  error,
  hint,
  children,
}: {
  label: string
  error?: string
  hint?: string
  children: (props: ControlProps) => ReactNode
}) {
  const id = useId()
  const note = error ?? hint
  return (
    <div>
      <label htmlFor={id} className="mb-1 block font-medium">
        {label}
      </label>
      {children({
        id,
        'aria-invalid': Boolean(error),
        'aria-describedby': note ? `${id}-note` : undefined,
      })}
      {note && (
        <p id={`${id}-note`} className={`mt-1 ${error ? 'text-bad' : 'text-muted'}`}>
          {note}
        </p>
      )}
    </div>
  )
}

interface ConditionRowProps {
  condition: DraftCondition
  error?: string
  onChange: (update: Partial<DraftCondition>) => void
  onRemove?: () => void
}

function ConditionRow({ condition, error, onChange, onRemove }: ConditionRowProps) {
  const { kind } = RULE_FIELDS[condition.field]
  const operators = operatorsFor(condition.field)
  const errorId = `${condition.id}-error`
  const valueProps = {
    'aria-label': 'Valor',
    value: condition.value,
    onChange: (event: { target: { value: string } }) => onChange({ value: event.target.value }),
  }
  return (
    <div className="border-l-2 border-accent pl-3">
      <div className="grid grid-cols-[1fr_auto] items-center gap-2 sm:grid-cols-[1.2fr_1.1fr_1fr_auto]">
        <select
          aria-label="Campo"
          value={condition.field}
          onChange={(event) => {
            const { id: _id, ...defaults } = newCondition(event.target.value as RuleField)
            onChange(defaults)
          }}
          className="input col-start-1"
        >
          {Object.entries(RULE_FIELDS).map(([field, { label }]) => (
            <option key={field} value={field}>
              {label}
            </option>
          ))}
        </select>
        <select
          aria-label="Operador"
          value={condition.operator}
          onChange={(event) => onChange({ operator: event.target.value as RuleOperator })}
          className="input col-start-1 sm:col-start-auto"
        >
          {operators.map((operator) => (
            <option key={operator} value={operator}>
              {OPERATOR_LABELS[operator]}
            </option>
          ))}
        </select>
        {kind === 'type' ? (
          <select {...valueProps} className="input col-start-1 sm:col-start-auto">
            {Object.entries(TYPE_LABELS).map(([type, label]) => (
              <option key={type} value={type}>
                {label}
              </option>
            ))}
          </select>
        ) : kind === 'boolean' ? (
          <select {...valueProps} className="input col-start-1 sm:col-start-auto">
            <option value="true">Sí</option>
            <option value="false">No</option>
          </select>
        ) : (
          <input
            {...valueProps}
            inputMode={kind === 'number' ? 'decimal' : 'text'}
            aria-invalid={Boolean(error)}
            aria-describedby={error ? errorId : undefined}
            className="input col-start-1 sm:col-start-auto"
          />
        )}
        <IconButton
          label="Quitar condición"
          disabled={!onRemove}
          onClick={onRemove}
          className="col-start-2 row-start-1 sm:col-start-auto sm:row-start-auto"
        >
          <X className="size-4" />
        </IconButton>
      </div>
      {error && (
        <p id={errorId} className="mt-1 text-bad">
          {error}
        </p>
      )}
    </div>
  )
}
