import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

export interface BarDatum {
  name: string
  value: number
  label: string
  detail: string
}

interface HorizontalBarsProps {
  title: string
  subtitle: string
  empty: string
  nameHeader: string
  valueHeader: string
  data: BarDatum[]
}

const ROW_HEIGHT = 40
const MAX_NAME = 20
const shorten = (name: string) =>
  name.length > MAX_NAME ? `${name.slice(0, MAX_NAME - 1).trimEnd()}…` : name

/**
 * Comparación de magnitudes: un solo color, porque la categoría ya la dice el eje,
 * y el valor escrito junto a cada barra en lugar de una escala.
 */
export function HorizontalBars({
  title,
  subtitle,
  empty,
  nameHeader,
  valueHeader,
  data,
}: HorizontalBarsProps) {
  return (
    <section aria-label={title} className="rounded-md border border-line bg-surface p-5">
      <h2 className="text-base font-semibold">{title}</h2>
      <p className="text-muted">{subtitle}</p>
      {data.length === 0 ? (
        <p className="py-12 text-center text-muted">{empty}</p>
      ) : (
        <>
          <div className="mt-4" style={{ height: data.length * ROW_HEIGHT }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data}
                layout="vertical"
                margin={{ top: 0, right: 96, bottom: 0, left: 0 }}
              >
                <XAxis type="number" hide domain={[0, 'dataMax']} />
                <YAxis
                  type="category"
                  dataKey="name"
                  width={140}
                  interval={0}
                  tickFormatter={shorten}
                  tick={{ fill: 'var(--ink)', fontSize: 13 }}
                  tickLine={false}
                  axisLine={{ stroke: 'var(--line)' }}
                />
                <Tooltip cursor={{ fill: 'var(--sunken)' }} content={<BarTooltip />} />
                <Bar
                  dataKey="value"
                  fill="var(--accent)"
                  barSize={18}
                  radius={[0, 4, 4, 0]}
                  isAnimationActive={false}
                >
                  <LabelList
                    dataKey="label"
                    position="right"
                    offset={8}
                    fill="var(--ink)"
                    fontSize={13}
                  />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <details className="mt-4 text-muted">
            <summary>Ver como tabla</summary>
            <table className="mt-2 w-full text-left">
              <thead className="border-b border-line">
                <tr>
                  <th scope="col" className="py-1.5 font-medium">
                    {nameHeader}
                  </th>
                  <th scope="col" className="text-right font-medium">
                    {valueHeader}
                  </th>
                  <th scope="col" className="hidden pl-6 font-medium sm:table-cell">
                    Detalle
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line text-ink">
                {data.map((item) => (
                  <tr key={item.name}>
                    <th scope="row" className="py-1.5 font-normal">
                      {item.name}
                    </th>
                    <td className="text-right tabular-nums">{item.label}</td>
                    <td className="hidden pl-6 text-muted sm:table-cell">{item.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}
    </section>
  )
}

interface BarTooltipProps {
  active?: boolean
  payload?: readonly { payload?: BarDatum }[]
}

function BarTooltip({ active, payload }: BarTooltipProps) {
  const item = payload?.[0]?.payload
  if (!active || !item) return null
  return (
    <div className="rounded border border-line bg-surface px-3 py-2 shadow-lg">
      <p className="font-semibold">{item.label}</p>
      <p>{item.name}</p>
      <p className="text-muted">{item.detail}</p>
    </div>
  )
}
