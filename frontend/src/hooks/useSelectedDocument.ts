import { useCallback } from 'react'
import { navigate, useUrlParam } from '../lib/url'

/** Documento abierto en la revisión. */
export function useSelectedDocument() {
  const selectedId = useUrlParam('doc')
  const isOpen = selectedId !== null
  const select = useCallback(
    // Solo abrir añade una entrada: pasar de un documento a otro no llena el historial.
    (id: string | null) => navigate({ doc: id }, { replace: isOpen }),
    [isOpen],
  )
  return [selectedId, select] as const
}
