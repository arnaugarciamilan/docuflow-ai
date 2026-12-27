import { type LucideIcon, Moon, Sun } from 'lucide-react'
import type { ReactNode } from 'react'
import { useHealth } from '../hooks/useDocuments'
import { useTheme } from '../hooks/useTheme'
import { IconButton } from './ui'

export interface NavItem {
  id: string
  label: string
  icon: LucideIcon
}

interface LayoutProps {
  items: NavItem[]
  current: string
  onNavigate: (id: string) => void
  children: ReactNode
}

export function Layout({ items, current, onNavigate, children }: LayoutProps) {
  const { theme, toggle } = useTheme()
  const dark = theme === 'dark'

  return (
    <div className="flex min-h-dvh flex-col md:flex-row">
      <aside className="flex items-center gap-4 border-b border-line bg-surface px-4 py-2 md:sticky md:top-0 md:h-dvh md:w-60 md:flex-col md:items-stretch md:gap-6 md:border-r md:border-b-0 md:px-3 md:py-5">
        <div className="flex items-center gap-2.5 md:px-2">
          <img src="/favicon.svg" alt="" className="size-7" />
          <span className="hidden text-base font-semibold tracking-tight sm:inline">
            DocuFlow AI
          </span>
        </div>
        <nav aria-label="Principal" className="flex flex-1 gap-1 md:flex-col">
          {items.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => onNavigate(id)}
              aria-current={id === current ? 'page' : undefined}
              className="flex items-center gap-2.5 rounded px-2.5 py-2 text-left font-medium text-muted hover:bg-sunken hover:text-ink aria-[current=page]:bg-accent-soft aria-[current=page]:text-accent"
            >
              <Icon className="size-4 shrink-0" aria-hidden />
              <span className="sr-only sm:not-sr-only">{label}</span>
            </button>
          ))}
        </nav>
        <div className="flex items-center justify-between gap-2 md:border-t md:border-line md:pt-3 md:pl-2">
          <ServiceStatus />
          <IconButton
            label={dark ? 'Usar tema claro' : 'Usar tema oscuro'}
            onClick={toggle}
            className="ml-auto"
          >
            {dark ? <Sun className="size-4" /> : <Moon className="size-4" />}
          </IconButton>
        </div>
      </aside>
      <main className="min-w-0 flex-1">
        <DemoNotice />
        {children}
      </main>
    </div>
  )
}

function DemoNotice() {
  const { data } = useHealth()
  if (!data?.demo) return null
  return (
    <p className="border-b border-line bg-accent-soft px-4 py-2 md:px-8">
      <strong className="font-semibold">Demo con documentos inventados.</strong> Trabajas en una
      copia privada que se borra tras un rato sin usarla. No subas documentos reales: los procesa la
      API de Gemini.
    </p>
  )
}

function ServiceStatus() {
  const { data, isError } = useHealth()
  if (isError) return <StatusLine tone="bg-bad" text="Servidor sin conexión" />
  if (!data) return null
  if (!data.gemini_configured) return <StatusLine tone="bg-warn" text="Falta la clave de Gemini" />
  return (
    <StatusLine
      tone="bg-ok"
      text={data.gemini_model}
      detail={
        data.database === 'postgresql'
          ? 'PostgreSQL'
          : data.using_fallback
            ? 'SQLite (PostgreSQL no responde)'
            : 'SQLite'
      }
    />
  )
}

function StatusLine({ tone, text, detail }: { tone: string; text: string; detail?: string }) {
  return (
    <div className="hidden min-w-0 text-xs text-muted md:block">
      <p className="flex items-center gap-2">
        <span className={`size-2 shrink-0 rounded-full ${tone}`} aria-hidden />
        <span className="truncate">{text}</span>
      </p>
      {detail && <p className="pl-4">{detail}</p>}
    </div>
  )
}
