import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import { AgentDrawer } from './AgentDrawer'

const answer = {
  answer: 'Hay **1 factura** ![x](https://malo.example/?d=secreto) [pulsa](https://malo.example)',
  tool_calls: [
    {
      name: 'search_documents',
      arguments: { document_type: 'factura', limit: 15 },
      result: { total_matches: 1, documents: [{ id: 'doc-9', title: 'Factura de Acme' }] },
    },
  ],
}

it('responde con sus fuentes, envía el historial y permite reintentar', async () => {
  const user = userEvent.setup()
  const bodies: { message: string; history: unknown[] }[] = []
  const replies = [
    () => Response.json(answer),
    () => Response.json({ detail: 'Gemini está saturado.' }, { status: 503 }),
    () => Response.json({ answer: 'Listo', tool_calls: [] }),
  ]
  vi.stubGlobal('fetch', async (_url: string, init: RequestInit) => {
    bodies.push(JSON.parse(init.body as string))
    return replies.shift()!()
  })
  const onOpen = vi.fn()
  const { container } = render(
    <QueryClientProvider client={new QueryClient()}>
      <AgentDrawer onOpenDocument={onOpen} />
    </QueryClientProvider>,
  )

  await user.click(screen.getByRole('button', { name: 'Pregunta a tus datos' }))
  await user.click(screen.getByRole('button', { name: /duplicada/ }))
  expect((await screen.findByText('1 factura')).tagName).toBe('STRONG')
  // El texto de un documento no puede colar imágenes ni enlaces externos.
  expect(container.querySelector('img, a')).toBeNull()
  expect(screen.getByText(/tipo Factura/)).toBeTruthy()
  await user.click(screen.getByText('Factura de Acme'))
  expect(onOpen).toHaveBeenCalledWith('doc-9')

  await user.type(screen.getByLabelText('Pregunta'), '¿Y ahora?{Enter}')
  expect(await screen.findByText('Gemini está saturado.')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Volver a preguntar' }))
  expect(await screen.findByText('Listo')).toBeTruthy()
  expect(screen.getAllByText('¿Y ahora?')).toHaveLength(1)
  expect(bodies.map((body) => body.history.length)).toEqual([0, 2, 2])
})
