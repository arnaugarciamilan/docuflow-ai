import {
  keepPreviousData,
  useMutation,
  useQueries,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import {
  deleteDocument,
  getDocument,
  getHealth,
  listDocuments,
  retryDocument,
  updateDocument,
} from '../api/documents'
import { isFinished } from '../lib/format'
import type { DocumentDetail, DocumentListParams, DocumentUpdate } from '../types/api'

const POLL_MS = 1200

export const documentKeys = {
  all: ['documents'] as const,
  list: (params: DocumentListParams) => ['documents', 'list', params] as const,
  detail: (id: string) => ['documents', 'detail', id] as const,
}

export const useHealth = () =>
  useQuery({ queryKey: ['health'], queryFn: getHealth, refetchInterval: 30_000 })

export function useDocumentList(params: DocumentListParams) {
  return useQuery({
    queryKey: documentKeys.list(params),
    queryFn: ({ signal }) => listDocuments(params, signal),
    placeholderData: keepPreviousData,
    // Solo se consulta de forma periódica mientras haya algo en marcha.
    refetchInterval: (query) =>
      query.state.data?.items.some((item) => !isFinished(item.pipeline_stage)) ? POLL_MS : false,
  })
}

const detailQuery = (id: string) => ({
  queryKey: documentKeys.detail(id),
  queryFn: ({ signal }: { signal: AbortSignal }) => getDocument(id, signal),
  refetchInterval: (query: { state: { data?: DocumentDetail } }) => {
    const document = query.state.data
    return document && !isFinished(document.pipeline_stage) ? POLL_MS : (false as const)
  },
})

export const useDocument = (id: string) => useQuery(detailQuery(id))

export const useDocumentsById = (ids: string[]) => useQueries({ queries: ids.map(detailQuery) })

export function useUpdateDocument(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (update: DocumentUpdate) => updateDocument(id, update),
    onSuccess: (document) => {
      client.setQueryData(documentKeys.detail(id), document)
      return client.invalidateQueries({ queryKey: ['documents', 'list'] })
    },
  })
}

export function useRetryDocument(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => retryDocument(id),
    onSuccess: () => client.invalidateQueries({ queryKey: documentKeys.all }),
  })
}

export function useDeleteDocument(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => deleteDocument(id),
    onSuccess: () => client.invalidateQueries({ queryKey: ['documents', 'list'] }),
  })
}
