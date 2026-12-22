import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Files } from 'lucide-react'
import { useState } from 'react'
import { ApiError } from './api/client'
import { DocumentsView } from './components/DocumentsView'
import { Layout, type NavItem } from './components/Layout'
import { ToastProvider } from './components/Toaster'

const createQueryClient = () =>
  new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 2_000,
        // Reintentar un 404 o un 422 no sirve de nada.
        retry: (count, error) =>
          count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  })

// La Fase 4 añade aquí el dashboard y las automatizaciones.
const NAV_ITEMS: NavItem[] = [{ id: 'documents', label: 'Documentos', icon: Files }]

export function App() {
  const [queryClient] = useState(createQueryClient)
  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <Layout items={NAV_ITEMS} current="documents" onNavigate={() => {}}>
          <DocumentsView />
        </Layout>
      </ToastProvider>
    </QueryClientProvider>
  )
}
