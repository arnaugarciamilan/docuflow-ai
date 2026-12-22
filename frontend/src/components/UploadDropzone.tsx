import { FileUp } from 'lucide-react'
import { type DragEvent, type SubmitEvent, useRef, useState } from 'react'
import { Button, buttonClass } from './ui'

const ACCEPT = '.pdf,.jpg,.jpeg,.png,.webp,.txt,.md,.eml'

interface UploadDropzoneProps {
  onFiles: (files: File[]) => void
  onText: (text: string, title: string) => Promise<void>
}

export function UploadDropzone({ onFiles, onText }: UploadDropzoneProps) {
  const [mode, setMode] = useState<'files' | 'text'>('files')
  return (
    <section aria-label="Añadir documentos" className="rounded-md border border-line bg-surface">
      <div className="flex gap-1 border-b border-line px-3 pt-2">
        <ModeButton active={mode === 'files'} onClick={() => setMode('files')}>
          Subir archivos
        </ModeButton>
        <ModeButton active={mode === 'text'} onClick={() => setMode('text')}>
          Pegar texto o correo
        </ModeButton>
      </div>
      {mode === 'files' ? <FileDrop onFiles={onFiles} /> : <TextForm onText={onText} />}
    </section>
  )
}

function ModeButton({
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
      className="-mb-px border-b-2 border-transparent px-2 pt-1 pb-2 font-medium text-muted hover:text-ink aria-pressed:border-accent aria-pressed:text-ink"
    >
      {children}
    </button>
  )
}

function FileDrop({ onFiles }: { onFiles: (files: File[]) => void }) {
  const input = useRef<HTMLInputElement>(null)
  // dragenter y dragleave también saltan en los hijos: se cuentan para no parpadear.
  const [depth, setDepth] = useState(0)

  const drop = (event: DragEvent) => {
    event.preventDefault()
    setDepth(0)
    const files = [...event.dataTransfer.files]
    if (files.length) onFiles(files)
  }

  return (
    <div
      onDragEnter={(event) => {
        event.preventDefault()
        setDepth((value) => value + 1)
      }}
      onDragLeave={() => setDepth((value) => Math.max(0, value - 1))}
      onDragOver={(event) => event.preventDefault()}
      onDrop={drop}
      className={`m-3 flex flex-wrap items-center gap-4 rounded border border-dashed px-5 py-6 ${
        depth ? 'border-accent bg-accent-soft' : 'border-field bg-sunken'
      }`}
    >
      <FileUp className="size-7 shrink-0 text-accent" strokeWidth={1.5} aria-hidden />
      <div className="min-w-0 flex-1 basis-56">
        <p className="font-medium">Arrastra aquí facturas, currículums, contratos o correos</p>
        <p className="text-muted">PDF, JPG, PNG, WEBP o texto. Puedes soltar varios a la vez.</p>
      </div>
      <button
        type="button"
        className={buttonClass('primary')}
        onClick={() => input.current?.click()}
      >
        Elegir archivos
      </button>
      <input
        ref={input}
        type="file"
        multiple
        accept={ACCEPT}
        aria-label="Elegir archivos"
        className="hidden"
        onChange={(event) => {
          const files = [...(event.target.files ?? [])]
          // Vaciarlo permite volver a elegir el mismo archivo.
          event.target.value = ''
          if (files.length) onFiles(files)
        }}
      />
    </div>
  )
}

function TextForm({ onText }: Pick<UploadDropzoneProps, 'onText'>) {
  const [text, setText] = useState('')
  const [title, setTitle] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event: SubmitEvent) => {
    event.preventDefault()
    if (text.trim().length < 10) {
      setError('Pega al menos 10 caracteres para poder extraer datos.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await onText(text.trim(), title.trim())
      setText('')
      setTitle('')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'No se ha podido enviar el texto.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="space-y-3 p-3">
      <label className="block">
        <span className="mb-1 block font-medium">Texto</span>
        <textarea
          value={text}
          onChange={(event) => setText(event.target.value)}
          rows={5}
          maxLength={200_000}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? 'text-error' : undefined}
          placeholder="Pega aquí el contenido del correo o del documento"
          className="input resize-y"
        />
      </label>
      {error && (
        <p id="text-error" role="alert" className="text-bad">
          {error}
        </p>
      )}
      <div className="flex flex-wrap items-end gap-3">
        <label className="min-w-0 flex-1 basis-56">
          <span className="mb-1 block font-medium">
            Título <span className="font-normal text-muted">(opcional)</span>
          </span>
          <input
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            maxLength={200}
            className="input"
          />
        </label>
        <Button type="submit" variant="primary" busy={busy}>
          Extraer datos
        </Button>
      </div>
    </form>
  )
}
