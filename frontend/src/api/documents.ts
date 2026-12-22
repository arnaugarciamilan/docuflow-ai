import type {
  DocumentDetail,
  DocumentFilters,
  DocumentListItem,
  DocumentListParams,
  DocumentListResponse,
  DocumentUpdate,
  ExportFormat,
  Health,
  IngestResponse,
} from '../types/api'
import { apiUrl, request, sendJson, toQuery } from './client'

export const getHealth = () => request<Health>('/api/health')

export const listDocuments = (params: DocumentListParams, signal?: AbortSignal) =>
  request<DocumentListResponse>(`/api/documents${toQuery(params)}`, { signal })

export const getDocument = (id: string, signal?: AbortSignal) =>
  request<DocumentDetail>(`/api/documents/${id}`, { signal })

export function uploadFiles(files: File[]): Promise<IngestResponse> {
  const body = new FormData()
  for (const file of files) body.append('files', file)
  return request<IngestResponse>('/api/documents/upload', { method: 'POST', body })
}

export const ingestText = (text: string, title: string) =>
  sendJson<DocumentListItem>('/api/documents/text', 'POST', { text, title: title || null })

export const updateDocument = (id: string, update: DocumentUpdate) =>
  sendJson<DocumentDetail>(`/api/documents/${id}`, 'PATCH', update)

export const retryDocument = (id: string) =>
  request<DocumentListItem>(`/api/documents/${id}/retry`, { method: 'POST' })

export const deleteDocument = (id: string) =>
  request<void>(`/api/documents/${id}`, { method: 'DELETE' })

export const exportUrl = (filters: DocumentFilters, format: ExportFormat) =>
  apiUrl(`/api/documents/export${toQuery({ ...filters, format })}`)
