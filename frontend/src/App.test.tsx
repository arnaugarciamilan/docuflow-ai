import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { StrictMode } from 'react'
import { beforeEach, expect, it, vi } from 'vitest'
import { App } from './App'
import type { DocumentDetail } from './types/api'

const base: DocumentDetail = {
  id: 'doc-1',
  source_type: 'text',
  original_filename: null,
  mime_type: 'text/plain',
  file_size: 10,
  pipeline_stage: 'saved',
  status: 'needs_review',
  error_message: null,
  document_type: 'factura',
  confidence_score: 0.9,
  title: 'Factura de Acme',
  entity_name: 'Acme',
  document_date: '2026-12-01',
  amount: 1200,
  currency: 'EUR',
  category: 'Software',
  needs_review: true,
  anomalies: ['Los importes no cuadran'],
  created_at: '2026-12-01T10:00:00Z',
  file_url: null,
  raw_text: 'Texto original de la factura',
  field_confidences: { amount: 0.55 },
  subtotal: 1000,
  tax_amount: 210,
  summary: null,
  language: 'es',
  extra_metadata: {},
  was_flagged: true,
  resolved_anomalies: [],
  processing_ms: 900,
  verified_at: null,
  updated_at: '2026-12-01T10:00:00Z',
}

let documents: DocumentDetail[]
let patches: unknown[]

beforeEach(() => {
  documents = [structuredClone(base)]
  patches = []
  vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
    const path = new URL(url, 'http://localhost').pathname
    const id = path.split('/')[3]
    if (path === '/api/health')
      return Response.json({ gemini_configured: true, database: 'sqlite' })
    if (path === '/api/documents/upload') {
      const file = (init.body as FormData).get('files') as File
      if (file.name.endsWith('.exe')) {
        return Response.json({
          accepted: [],
          rejected: [{ filename: file.name, reason: 'Formato no admitido.' }],
        })
      }
      const created = { ...base, id: file.name, title: file.name, status: 'auto_approved' as const }
      documents.push(created)
      return Response.json({ accepted: [created], rejected: [] })
    }
    if (init.method === 'PATCH') {
      const { approve, ...changes } = JSON.parse(init.body as string)
      patches.push({ approve, ...changes })
      documents = documents.map((item) =>
        item.id === id ? { ...item, ...changes, status: 'verified', anomalies: [] } : item,
      )
    }
    if (id) return Response.json(documents.find((item) => item.id === id))
    return Response.json({ items: documents, total: documents.length, page: 1, page_size: 20 })
  })
})

async function openReview() {
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Factura de Acme' }))
  const dialog = await screen.findByRole('dialog', { name: 'Factura de Acme' })
  await within(dialog).findByLabelText('Total')
  return { user, dialog: within(dialog) }
}

it('muestra el original, las anomalías y la confianza por campo', async () => {
  const { dialog } = await openReview()
  expect(dialog.getByText('Texto original de la factura')).toBeTruthy()
  expect(dialog.getByText('Los importes no cuadran')).toBeTruthy()
  expect(dialog.getByText('55 %')).toBeTruthy()
  expect(dialog.getByText('Base, impuestos y retención suman 1.210,00')).toBeTruthy()
})

it('aprueba enviando solo lo corregido', async () => {
  const { user, dialog } = await openReview()
  const total = dialog.getByLabelText('Total')
  await user.clear(total)
  await user.type(total, '1.210')
  expect(dialog.getByText('Editado')).toBeTruthy()
  await user.click(dialog.getByRole('button', { name: 'Aprobar y validar' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(patches).toEqual([{ approve: true, amount: 1210 }])
  expect(await screen.findByText('Documento aprobado.')).toBeTruthy()
})

it('no guarda importes que no entiende', async () => {
  const { user, dialog } = await openReview()
  await user.type(dialog.getByLabelText('Total'), 'x')
  await user.click(dialog.getByRole('button', { name: 'Aprobar y validar' }))
  expect(dialog.getByText(/Escribe un importe/)).toBeTruthy()
  expect(patches).toEqual([])
})

it('avisa antes de perder cambios', async () => {
  const { user, dialog } = await openReview()
  await user.type(dialog.getByLabelText('Emisor'), ' SL')
  await user.click(dialog.getByRole('button', { name: 'Cerrar' }))
  expect(dialog.getByText('Tienes cambios sin guardar.')).toBeTruthy()
  await user.click(dialog.getByRole('button', { name: 'Descartar cambios' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})

it('sube varios archivos y explica los rechazados', async () => {
  const user = userEvent.setup({ applyAccept: false })
  // StrictMode repite las actualizaciones de estado y descubre las que no son puras.
  render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
  await user.upload(screen.getByLabelText('Elegir archivos', { selector: 'input' }), [
    new File(['a'], 'uno.pdf'),
    new File(['b'], 'malo.exe'),
    new File(['c'], 'dos.pdf'),
  ])
  const queue = within(await screen.findByRole('region', { name: 'Documentos enviados' }))
  expect(await queue.findByText('Todo procesado')).toBeTruthy()
  expect(queue.getByText('Formato no admitido.')).toBeTruthy()
  expect(queue.getAllByText('Aprobado por reglas')).toHaveLength(2)
})
