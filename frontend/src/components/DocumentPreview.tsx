import { ExternalLink, ZoomIn, ZoomOut } from 'lucide-react'
import { useState } from 'react'
import { apiUrl } from '../api/client'
import { documentName, formatPercent } from '../lib/format'
import type { DocumentDetail } from '../types/api'
import { buttonClass, IconButton } from './ui'

/** Documento original: PDF en el visor del navegador, imagen con zoom o texto. */
export function DocumentPreview({ document }: { document: DocumentDetail }) {
  const url = document.file_url && apiUrl(document.file_url)

  if (document.raw_text !== null) return <TextPreview text={document.raw_text} />
  if (!url) return <p className="m-auto text-muted">Este documento no tiene archivo original.</p>
  if (document.mime_type.startsWith('image/')) {
    return <ImagePreview url={url} name={documentName(document)} />
  }
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <iframe
        src={`${url}#navpanes=0&view=FitH`}
        title={`Vista previa de ${documentName(document)}`}
        className="min-h-0 w-full flex-1"
      />
      <OpenOriginal url={url} />
    </div>
  )
}

function OpenOriginal({ url }: { url: string }) {
  return (
    <a href={url} target="_blank" rel="noreferrer" className={`${buttonClass('ghost')} self-end`}>
      <ExternalLink className="size-4" aria-hidden />
      Abrir en otra pestaña
    </a>
  )
}

const ZOOM_LEVELS = [0.5, 0.75, 1, 1.5, 2, 3, 4]

function ImagePreview({ url, name }: { url: string; name: string }) {
  const [level, setLevel] = useState(ZOOM_LEVELS.indexOf(1))
  const zoom = ZOOM_LEVELS[level] ?? 1
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {/* Con foco, las flechas del teclado desplazan la imagen ampliada. */}
      <div
        className="min-h-0 flex-1 overflow-auto p-4"
        tabIndex={0}
        role="region"
        aria-label={name}
      >
        <img
          src={url}
          alt={`Documento original: ${name}`}
          className="mx-auto max-w-none shadow-md"
          style={{ width: `${zoom * 100}%` }}
        />
      </div>
      <div className="flex items-center gap-1 border-t border-line bg-surface px-2 py-1">
        <IconButton label="Alejar" disabled={level === 0} onClick={() => setLevel(level - 1)}>
          <ZoomOut className="size-4" />
        </IconButton>
        <span className="w-12 text-center text-muted tabular-nums">{formatPercent(zoom)}</span>
        <IconButton
          label="Acercar"
          disabled={level === ZOOM_LEVELS.length - 1}
          onClick={() => setLevel(level + 1)}
        >
          <ZoomIn className="size-4" />
        </IconButton>
        <span className="flex-1" />
        <OpenOriginal url={url} />
      </div>
    </div>
  )
}

function TextPreview({ text }: { text: string }) {
  return (
    <div
      className="min-h-0 flex-1 overflow-auto p-4 md:p-8"
      tabIndex={0}
      role="region"
      aria-label="Texto original"
    >
      <div className="mx-auto max-w-2xl bg-surface p-6 text-[15px] leading-relaxed wrap-anywhere whitespace-pre-wrap shadow-md md:p-10">
        {text}
      </div>
    </div>
  )
}
