import { Plus, X } from 'lucide-react'
import { metadataLabel, type MetadataRow } from '../lib/metadata'
import { Button, IconButton } from './ui'

interface MetadataEditorProps {
  rows: MetadataRow[]
  onChange: (rows: MetadataRow[]) => void
}

export function MetadataEditor({ rows, onChange }: MetadataEditorProps) {
  const update = (id: string, change: Partial<MetadataRow>) =>
    onChange(rows.map((row) => (row.id === id ? { ...row, ...change } : row)))

  return (
    <fieldset>
      <legend className="mb-2 text-base font-semibold">Otros datos</legend>
      {rows.length > 0 && (
        <ul className="mb-2 divide-y divide-line border-y border-line">
          {rows.map((row) => {
            const name = row.key ? metadataLabel(row.key) : 'dato nuevo'
            return (
              <li key={row.id} className="grid grid-cols-[2fr_3fr_auto] items-center gap-2 py-1.5">
                {row.original === undefined ? (
                  <input
                    aria-label="Nombre del dato"
                    placeholder="Nombre"
                    value={row.key}
                    onChange={(event) => update(row.id, { key: event.target.value })}
                    className="input"
                  />
                ) : (
                  <span className="text-muted">{name}</span>
                )}
                <input
                  aria-label={`Valor de ${name}`}
                  value={row.text}
                  onChange={(event) => update(row.id, { text: event.target.value })}
                  className="input"
                />
                <IconButton
                  label={`Quitar ${name}`}
                  onClick={() => onChange(rows.filter((item) => item.id !== row.id))}
                >
                  <X className="size-4" />
                </IconButton>
              </li>
            )
          })}
        </ul>
      )}
      <Button
        variant="ghost"
        onClick={() => onChange([...rows, { id: crypto.randomUUID(), key: '', text: '' }])}
      >
        <Plus className="size-4" aria-hidden />
        Añadir dato
      </Button>
    </fieldset>
  )
}
