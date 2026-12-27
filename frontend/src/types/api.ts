/** Tipos de la API. Reflejan los esquemas de backend/schemas.py. */

export type DocumentType = 'factura' | 'curriculum' | 'correo' | 'contrato' | 'otro'
export type PipelineStage = 'uploading' | 'extracting' | 'validating' | 'saved' | 'failed'
export type DocumentStatus = 'processing' | 'needs_review' | 'auto_approved' | 'verified' | 'failed'
export type SortField = 'created_at' | 'document_date' | 'amount' | 'confidence_score'
export type SortOrder = 'asc' | 'desc'
export type ExportFormat = 'csv' | 'xlsx'

export interface DocumentListItem {
  id: string
  source_type: 'file' | 'text'
  original_filename: string | null
  mime_type: string
  file_size: number
  pipeline_stage: PipelineStage
  status: DocumentStatus
  error_message: string | null
  document_type: DocumentType | null
  confidence_score: number | null
  title: string | null
  entity_name: string | null
  document_date: string | null
  amount: number | null
  currency: string | null
  category: string | null
  needs_review: boolean
  anomalies: string[]
  created_at: string
}

export type Metadata = Record<string, unknown>

export interface DocumentDetail extends DocumentListItem {
  file_url: string | null
  raw_text: string | null
  field_confidences: Record<string, number>
  subtotal: number | null
  tax_amount: number | null
  summary: string | null
  language: string | null
  extra_metadata: Metadata
  was_flagged: boolean
  resolved_anomalies: string[]
  processing_ms: number | null
  verified_at: string | null
  updated_at: string
}

export interface DocumentListResponse {
  items: DocumentListItem[]
  total: number
  page: number
  page_size: number
}

export interface IngestResponse {
  accepted: DocumentListItem[]
  rejected: { filename: string; reason: string }[]
}

export interface DocumentChanges {
  document_type?: DocumentType
  title?: string | null
  entity_name?: string | null
  document_date?: string | null
  subtotal?: number | null
  tax_amount?: number | null
  amount?: number | null
  currency?: string | null
  category?: string | null
  summary?: string | null
  language?: string | null
  extra_metadata?: Metadata
}

export interface DocumentUpdate extends DocumentChanges {
  approve: boolean
}

export interface DocumentFilters {
  search: string
  document_type: DocumentType | ''
  status: DocumentStatus | ''
}

export interface DocumentListParams extends DocumentFilters {
  page: number
  page_size: number
  sort: SortField
  order: SortOrder
}

export interface Health {
  status: 'ok'
  version: string
  database: 'postgresql' | 'sqlite'
  using_fallback: boolean
  gemini_configured: boolean
  gemini_model: string
  demo: boolean
}

export interface CurrencyTotal {
  currency: string
  total: number
}

export interface CategorySpend {
  category: string
  total: number
  count: number
}

export interface Dashboard {
  kpis: {
    total_processed: number
    pending_review: number
    invoiced_volume_eur: number
    other_currencies: CurrencyTotal[]
    automation_rate: number | null
    estimated_minutes_saved: number
  }
  spend_by_category: CategorySpend[]
  documents_by_type: { document_type: DocumentType; count: number }[]
}

export type RuleField =
  | 'document_type'
  | 'entity_name'
  | 'category'
  | 'currency'
  | 'language'
  | 'subtotal'
  | 'tax_amount'
  | 'amount'
  | 'confidence_score'
  | 'needs_review'
export type RuleOperator = 'eq' | 'neq' | 'gt' | 'gte' | 'lt' | 'lte' | 'contains'

export interface RuleCondition {
  field: RuleField
  operator: RuleOperator
  value: string | number | boolean
}

export interface RuleInput {
  name: string
  description: string | null
  is_active: boolean
  match_mode: 'all' | 'any'
  conditions: RuleCondition[]
  action_type: 'webhook' | 'internal_test'
  webhook_url: string | null
}

export interface Rule extends RuleInput {
  id: string
  last_triggered_at: string | null
  created_at: string
  updated_at: string
}

export interface AutomationLog {
  id: string
  rule_id: string | null
  document_id: string | null
  rule_name: string
  document_title: string | null
  target_url: string
  payload: Record<string, unknown>
  success: boolean
  status_code: number | null
  response_excerpt: string | null
  error_message: string | null
  duration_ms: number | null
  created_at: string
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface ToolCall {
  name: string
  arguments: Record<string, unknown>
  result: Record<string, unknown>
}

export interface AgentAnswer {
  answer: string
  tool_calls: ToolCall[]
}
