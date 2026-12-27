import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ChartNoAxesColumn, Files, Webhook } from 'lucide-react'
import { lazy, Suspense, useState } from 'react'
import { ApiError } from './api/client'
import { AgentDrawer } from './components/AgentDrawer'
import { AutomationsView } from './components/AutomationsView'
import { DocumentsView } from './components/DocumentsView'
import { Layout, type NavItem } from './components/Layout'
import { ToastProvider } from './components/Toaster'
import { useIngest } from './hooks/useIngest'
import { navigate, useUrlParam } from './lib/url'

// Recharts pesa más que el resto de la aplicación: se carga solo al abrir el dashboard.
const AnalyticsView = lazy(() =>
  import('./components/AnalyticsView').then((module) => ({ default: module.AnalyticsView })),
)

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

const NAV_ITEMS: NavItem[] = [
  { id: 'documentos', label: 'Documentos', icon: Files },
  { id: 'dashboard', label: 'Dashboard', icon: ChartNoAxesColumn },
  { id: 'automatizaciones', label: 'Automatizaciones', icon: Webhook },
]

const goTo = (view: string) => navigate({ vista: view === 'documentos' ? null : view, doc: null })
const openDocument = (id: string) => navigate({ vista: null, doc: id })

export function App() {
  const [queryClient] = useState(createQueryClient)
  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <Workspace />
      </ToastProvider>
    </QueryClientProvider>
  )
}

function Workspace() {
  const requested = useUrlParam('vista')
  const view = NAV_ITEMS.find((item) => item.id === requested)?.id ?? 'documentos'
  const ingest = useIngest()

  return (
    <Layout items={NAV_ITEMS} current={view} onNavigate={goTo}>
      {view === 'documentos' && <DocumentsView ingest={ingest} />}
      {view === 'dashboard' && (
        <Suspense fallback={null}>
          <AnalyticsView onShowDocuments={() => goTo('documentos')} />
        </Suspense>
      )}
      {view === 'automatizaciones' && <AutomationsView onOpenDocument={openDocument} />}
      <AgentDrawer onOpenDocument={openDocument} />
    </Layout>
  )
}
