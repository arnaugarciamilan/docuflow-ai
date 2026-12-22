import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useState } from 'react'
import { ingestText, uploadFiles } from '../api/documents'
import { isFinished } from '../lib/format'
import type { DocumentDetail, PipelineStage } from '../types/api'
import { useDocumentsById } from './useDocuments'

/** Cada archivo va en su petición, para que su avance y sus errores sean independientes. */
const PARALLEL_UPLOADS = 3

interface Entry {
  key: string
  name: string
  documentId?: string
  error?: string
}

export interface IngestItem {
  key: string
  name: string
  stage: PipelineStage
  error?: string
  document?: DocumentDetail
}

const messageOf = (error: unknown) => (error instanceof Error ? error.message : 'Error desconocido')

/** Cola de esta sesión: une la subida local con el progreso que informa el servidor. */
export function useIngest() {
  const client = useQueryClient()
  const [entries, setEntries] = useState<Entry[]>([])
  const patch = useCallback((key: string, change: Partial<Entry>) => {
    setEntries((current) =>
      current.map((entry) => (entry.key === key ? { ...entry, ...change } : entry)),
    )
  }, [])

  const addFiles = useCallback(
    async (files: File[]) => {
      const queue = files.map((file) => ({ key: crypto.randomUUID(), name: file.name, file }))
      // Se copia ahora: `queue` se vacía mientras React aún puede no haber actualizado.
      const added = queue.map(({ key, name }) => ({ key, name }))
      setEntries((current) => [...added, ...current])

      const worker = async () => {
        for (let item = queue.shift(); item; item = queue.shift()) {
          try {
            const { accepted, rejected } = await uploadFiles([item.file])
            const documentId = accepted[0]?.id
            patch(item.key, documentId ? { documentId } : { error: rejected[0]?.reason })
          } catch (error) {
            patch(item.key, { error: messageOf(error) })
          }
        }
      }
      await Promise.all(Array.from({ length: PARALLEL_UPLOADS }, worker))
      await client.invalidateQueries({ queryKey: ['documents', 'list'] })
    },
    [client, patch],
  )

  const addText = useCallback(
    async (text: string, title: string) => {
      const document = await ingestText(text, title)
      setEntries((current) => [
        { key: document.id, name: title || 'Texto pegado', documentId: document.id },
        ...current,
      ])
      await client.invalidateQueries({ queryKey: ['documents', 'list'] })
    },
    [client],
  )

  const tracked = entries.flatMap((entry) => (entry.documentId ? [entry.documentId] : []))
  const queries = useDocumentsById(tracked)
  const documents = new Map(queries.flatMap(({ data }) => (data ? [[data.id, data]] : [])))

  const items: IngestItem[] = entries.map(({ key, name, documentId, error }) => {
    const document = documentId ? documents.get(documentId) : undefined
    return {
      key,
      name,
      document,
      error: error ?? document?.error_message ?? undefined,
      stage: error ? 'failed' : (document?.pipeline_stage ?? 'uploading'),
    }
  })

  // Cuando un documento termina, la tabla se actualiza sin esperar al siguiente sondeo.
  const finishedCount = items.filter((item) => item.document && isFinished(item.stage)).length
  useEffect(() => {
    if (finishedCount) void client.invalidateQueries({ queryKey: ['documents', 'list'] })
  }, [client, finishedCount])

  const clearFinished = () => {
    const active = new Set(items.filter((item) => !isFinished(item.stage)).map((item) => item.key))
    setEntries((current) => current.filter((entry) => active.has(entry.key)))
  }
  const forget = useCallback((documentId: string) => {
    setEntries((current) => current.filter((entry) => entry.documentId !== documentId))
  }, [])

  return { items, addFiles, addText, clearFinished, forget }
}
