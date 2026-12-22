import { STAGES } from '../lib/format'
import type { PipelineStage } from '../types/api'

/** Cuatro tramos: completos los superados, animado el actual. */
export function PipelineProgress({
  stage,
  stacked = false,
}: {
  stage: PipelineStage
  stacked?: boolean
}) {
  const failed = stage === 'failed'
  const current = STAGES.findIndex((item) => item.stage === stage)
  const done = stage === 'saved'
  const label = failed ? 'Con error' : (STAGES[current]?.label ?? '')

  return (
    <div className={`flex gap-x-3 gap-y-1.5 ${stacked ? 'flex-col' : 'items-center'}`}>
      <div className="flex w-28 shrink-0 gap-1" aria-hidden>
        {STAGES.map((item, index) => {
          const active = !failed && !done && index === current
          const filled = done || (!failed && index < current)
          const color = failed ? 'bg-bad' : filled ? 'bg-ok' : active ? 'bg-accent' : 'bg-line'
          return (
            <span
              key={item.stage}
              className={`h-1.5 flex-1 ${color} ${active ? 'animate-pulse' : ''}`}
            />
          )
        })}
      </div>
      <span className={failed ? 'text-bad' : 'text-muted'}>{label}</span>
    </div>
  )
}
