import { useCallback, useEffect, useState } from 'react'

const PARAM = 'doc'
const read = () => new URLSearchParams(window.location.search).get(PARAM)

/** Documento abierto, guardado en la URL: se puede enlazar y el botón Atrás lo cierra. */
export function useSelectedDocument() {
  const [selectedId, setSelectedId] = useState(read)

  useEffect(() => {
    const sync = () => setSelectedId(read())
    window.addEventListener('popstate', sync)
    return () => window.removeEventListener('popstate', sync)
  }, [])

  const select = useCallback((id: string | null) => {
    const url = new URL(window.location.href)
    const wasOpen = url.searchParams.has(PARAM)
    if (id) url.searchParams.set(PARAM, id)
    else url.searchParams.delete(PARAM)
    // Solo abrir añade una entrada: pasar de un documento a otro no llena el historial.
    if (wasOpen) window.history.replaceState(null, '', url)
    else window.history.pushState(null, '', url)
    setSelectedId(id)
  }, [])

  return [selectedId, select] as const
}
