import { CircleAlert, CircleCheck } from 'lucide-react'
import { createContext, type ReactNode, use, useCallback, useEffect, useRef, useState } from 'react'

type Notify = (message: string, tone?: 'ok' | 'bad') => void

const ToastContext = createContext<Notify>(() => {})
export const useToast = () => use(ToastContext)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<{ id: number; message: string; tone: 'ok' | 'bad' }>()
  const region = useRef<HTMLDivElement>(null)

  const notify = useCallback<Notify>((message, tone = 'ok') => {
    setToast({ id: Date.now(), message, tone })
  }, [])

  useEffect(() => {
    if (!toast) return
    // Como popover se dibuja por encima de los <dialog> modales abiertos.
    region.current?.hidePopover?.()
    region.current?.showPopover?.()
    const timer = setTimeout(() => setToast(undefined), 5000)
    return () => clearTimeout(timer)
  }, [toast])

  const Icon = toast?.tone === 'bad' ? CircleAlert : CircleCheck
  return (
    <ToastContext value={notify}>
      {children}
      <div
        ref={region}
        popover="manual"
        role="status"
        className="inset-auto bottom-6 w-max max-w-[calc(100vw-2rem)] left-1/2 -translate-x-1/2 bg-transparent"
      >
        {toast && (
          <p className="flex items-center gap-2 rounded bg-ink px-4 py-2.5 text-canvas shadow-lg">
            <Icon className="size-4 shrink-0" aria-hidden />
            {toast.message}
          </p>
        )}
      </div>
    </ToastContext>
  )
}
