import { useSyncExternalStore } from 'react'

/** Estado guardado en la URL: se puede enlazar y funciona con el botón Atrás. */
export function navigate(params: Record<string, string | null>, { replace = false } = {}) {
  const url = new URL(window.location.href)
  for (const [key, value] of Object.entries(params)) {
    if (value === null) url.searchParams.delete(key)
    else url.searchParams.set(key, value)
  }
  if (replace) window.history.replaceState(null, '', url)
  else window.history.pushState(null, '', url)
  // El navegador solo avisa al ir atrás o adelante.
  window.dispatchEvent(new PopStateEvent('popstate'))
}

function subscribe(listener: () => void) {
  window.addEventListener('popstate', listener)
  return () => window.removeEventListener('popstate', listener)
}

export const useUrlParam = (name: string) =>
  useSyncExternalStore(subscribe, () => new URLSearchParams(window.location.search).get(name))
