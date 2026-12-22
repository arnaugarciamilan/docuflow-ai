import type { ReactNode } from 'react'
import { confidenceTone, formatPercent, type Tone } from '../lib/format'

const BAR: Record<Tone, string> = { ok: 'bg-ok', warn: 'bg-warn', bad: 'bg-bad' }
const BADGE: Record<Tone, string> = {
  ok: 'bg-ok-soft text-ok',
  warn: 'bg-warn-soft text-warn',
  bad: 'bg-bad-soft text-bad',
}

interface ConfidenceFieldProps {
  id: string
  label: string
  /** Sin valor cuando la IA no puntúa este campo. */
  confidence?: number
  edited: boolean
  error?: string
  hint?: string
  className?: string
  children: ReactNode
}

/**
 * Campo con margen de corrección: la barra izquierda se llena según la confianza de la IA.
 */
export function ConfidenceField({
  id,
  label,
  confidence,
  edited,
  error,
  hint,
  className = '',
  children,
}: ConfidenceFieldProps) {
  const scored = confidence !== undefined && !edited
  const tone = confidenceTone(confidence ?? 0)
  return (
    <div className={`flex gap-3 ${className}`}>
      <div className="flex w-1 shrink-0 flex-col justify-end bg-line" aria-hidden>
        {scored && <div className={BAR[tone]} style={{ height: `${confidence * 100}%` }} />}
        {edited && <div className="h-full bg-accent" />}
      </div>
      <div className="min-w-0 flex-1">
        <div className="mb-1 flex min-h-5 items-center justify-between gap-2">
          <label htmlFor={id} className="font-medium">
            {label}
          </label>
          {scored && (
            <span
              title={`Confianza de la IA en este campo: ${formatPercent(confidence)}`}
              className={`rounded-sm px-1.5 text-xs font-medium tabular-nums ${BADGE[tone]}`}
            >
              {formatPercent(confidence)}
            </span>
          )}
          {edited && <span className="text-xs font-medium text-accent">Editado</span>}
        </div>
        {children}
        {(error || hint) && (
          <p id={`${id}-note`} className={`mt-1 ${error ? 'text-bad' : 'text-muted'}`}>
            {error ?? hint}
          </p>
        )}
      </div>
    </div>
  )
}
