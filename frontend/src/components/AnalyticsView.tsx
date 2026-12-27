import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { getDashboard } from '../api/analytics'
import { formatDuration, formatMoney, formatPercent, TYPE_LABELS } from '../lib/format'
import type { CategorySpend, Dashboard } from '../types/api'
import { type BarDatum, HorizontalBars } from './HorizontalBars'
import { Button, Spinner } from './ui'

const MAX_CATEGORIES = 8

interface AnalyticsViewProps {
  onShowDocuments: () => void
}

export function AnalyticsView({ onShowDocuments }: AnalyticsViewProps) {
  const { data, error, refetch } = useQuery({ queryKey: ['dashboard'], queryFn: getDashboard })
  return (
    <div className="mx-auto max-w-7xl space-y-5 p-4 pb-24 md:p-8 md:pb-24">
      <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
      {data ? (
        data.kpis.total_processed ? (
          <Metrics data={data} onShowDocuments={onShowDocuments} />
        ) : (
          <Notice text="Cuando proceses documentos, aquí verás el gasto y el tiempo ahorrado.">
            <Button variant="primary" onClick={onShowDocuments}>
              Subir documentos
            </Button>
          </Notice>
        )
      ) : error ? (
        <Notice text={error.message}>
          <Button onClick={() => refetch()}>Reintentar</Button>
        </Notice>
      ) : (
        <Notice text="Calculando métricas">
          <Spinner />
        </Notice>
      )}
    </div>
  )
}

function Notice({ text, children }: { text: string; children: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-md border border-line bg-surface px-4 py-16 text-center text-muted">
      <p>{text}</p>
      {children}
    </div>
  )
}

function Metrics({ data, onShowDocuments }: { data: Dashboard } & AnalyticsViewProps) {
  const { kpis } = data
  const others = kpis.other_currencies.map(({ currency, total }) =>
    currency.length === 3 ? formatMoney(total, currency) : `${formatMoney(total, null)} sin divisa`,
  )
  const spend = groupCategories(data.spend_by_category)
  const spendTotal = data.spend_by_category.reduce((sum, item) => sum + item.total, 0)

  return (
    <>
      <dl className="grid overflow-hidden rounded-md border border-line bg-line gap-px sm:grid-cols-2 xl:grid-cols-4">
        <Metric label="Volumen facturado" value={formatMoney(kpis.invoiced_volume_eur, 'EUR')}>
          {others.length ? `Además, ${others.join(' y ')}` : 'Suma de todas las facturas en euros'}
        </Metric>
        <Metric label="Documentos procesados" value={kpis.total_processed.toLocaleString('es-ES')}>
          {kpis.pending_review ? (
            <button
              type="button"
              onClick={onShowDocuments}
              className="font-medium text-warn underline underline-offset-2"
            >
              {kpis.pending_review === 1
                ? '1 pendiente de revisar'
                : `${kpis.pending_review} pendientes de revisar`}
            </button>
          ) : (
            'Nada pendiente de revisar'
          )}
        </Metric>
        <Metric
          label="Tasa de automatización"
          value={kpis.automation_rate === null ? 'Sin datos' : formatPercent(kpis.automation_rate)}
        >
          Documentos sin ninguna alerta
        </Metric>
        <Metric label="Tiempo ahorrado" value={formatDuration(kpis.estimated_minutes_saved)}>
          Estimación según los documentos sin alertas
        </Metric>
      </dl>

      <div className="grid gap-5 xl:grid-cols-2">
        <HorizontalBars
          title="Gasto por categoría"
          subtitle="Facturas en euros"
          empty="Todavía no hay facturas en euros."
          nameHeader="Categoría"
          valueHeader="Gasto"
          data={spend.map((item) => ({
            name: item.category,
            value: item.total,
            label: formatMoney(item.total, 'EUR'),
            detail: `${count(item.count, 'factura')}, ${formatPercent(spendTotal ? item.total / spendTotal : 0)} del gasto`,
          }))}
        />
        <HorizontalBars
          title="Documentos por tipo"
          subtitle="Todos los procesados"
          empty="Todavía no hay documentos."
          nameHeader="Tipo"
          valueHeader="Documentos"
          data={data.documents_by_type.map((item): BarDatum => ({
            name: TYPE_LABELS[item.document_type],
            value: item.count,
            label: item.count.toLocaleString('es-ES'),
            detail: `${formatPercent(item.count / kpis.total_processed)} del total`,
          }))}
        />
      </div>
    </>
  )
}

const count = (value: number, noun: string) => `${value} ${noun}${value === 1 ? '' : 's'}`

/** Junta las categorías pequeñas para que el gráfico se lea de un vistazo. */
function groupCategories(items: CategorySpend[]): CategorySpend[] {
  if (items.length <= MAX_CATEGORIES) return items
  const rest = items.slice(MAX_CATEGORIES - 1)
  return [
    ...items.slice(0, MAX_CATEGORIES - 1),
    {
      category: `Otras ${rest.length} categorías`,
      total: rest.reduce((sum, item) => sum + item.total, 0),
      count: rest.reduce((sum, item) => sum + item.count, 0),
    },
  ]
}

function Metric({ label, value, children }: { label: string; value: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1 bg-surface p-5">
      <dt className="text-muted">{label}</dt>
      <dd className="text-2xl font-semibold tracking-tight">{value}</dd>
      <dd className="text-muted">{children}</dd>
    </div>
  )
}
