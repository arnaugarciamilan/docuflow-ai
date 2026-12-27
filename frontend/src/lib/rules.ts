import type { Rule, RuleCondition, RuleField, RuleInput, RuleOperator } from '../types/api'
import { parseAmount, TYPE_LABELS } from './format'

type FieldKind = 'number' | 'boolean' | 'text' | 'type'

export const RULE_FIELDS: Record<RuleField, { label: string; kind: FieldKind }> = {
  document_type: { label: 'Tipo de documento', kind: 'type' },
  amount: { label: 'Importe total', kind: 'number' },
  subtotal: { label: 'Base imponible', kind: 'number' },
  tax_amount: { label: 'Impuestos', kind: 'number' },
  entity_name: { label: 'Entidad', kind: 'text' },
  category: { label: 'Categoría', kind: 'text' },
  currency: { label: 'Divisa', kind: 'text' },
  language: { label: 'Idioma', kind: 'text' },
  confidence_score: { label: 'Confianza (de 0 a 1)', kind: 'number' },
  needs_review: { label: 'Necesita revisión', kind: 'boolean' },
}

export const OPERATOR_LABELS: Record<RuleOperator, string> = {
  eq: 'es igual a',
  neq: 'es distinto de',
  gt: 'es mayor que',
  gte: 'es mayor o igual que',
  lt: 'es menor que',
  lte: 'es menor o igual que',
  contains: 'contiene',
}

const OPERATORS: Record<FieldKind, RuleOperator[]> = {
  number: ['gt', 'gte', 'lt', 'lte', 'eq', 'neq'],
  text: ['eq', 'neq', 'contains'],
  type: ['eq', 'neq'],
  boolean: ['eq'],
}

export const operatorsFor = (field: RuleField) => OPERATORS[RULE_FIELDS[field].kind]

/** Condición mientras se edita: el valor siempre es texto. */
export interface DraftCondition {
  id: string
  field: RuleField
  operator: RuleOperator
  value: string
}

export interface RuleDraft {
  name: string
  match_mode: Rule['match_mode']
  conditions: DraftCondition[]
  action_type: Rule['action_type']
  webhook_url: string
}

const DEFAULT_VALUES: Record<FieldKind, string> = {
  number: '',
  text: '',
  type: 'factura',
  boolean: 'true',
}

export const newCondition = (field: RuleField): DraftCondition => ({
  id: crypto.randomUUID(),
  field,
  operator: operatorsFor(field)[0]!,
  value: DEFAULT_VALUES[RULE_FIELDS[field].kind],
})

export function toDraft(rule?: Rule, demo = false): RuleDraft {
  if (!rule) {
    return {
      name: '',
      match_mode: 'all',
      conditions: [newCondition('document_type'), newCondition('amount')],
      action_type: demo ? 'internal_test' : 'webhook',
      webhook_url: '',
    }
  }
  return {
    name: rule.name,
    match_mode: rule.match_mode,
    conditions: rule.conditions.map((condition) => ({
      ...condition,
      id: crypto.randomUUID(),
      value:
        typeof condition.value === 'number'
          ? String(condition.value).replace('.', ',')
          : String(condition.value),
    })),
    action_type: rule.action_type,
    webhook_url: rule.webhook_url ?? '',
  }
}

/** Errores por campo; las condiciones usan su id como clave. */
export function validateDraft(draft: RuleDraft): Record<string, string> {
  const errors: Record<string, string> = {}
  if (!draft.name.trim()) errors.name = 'Ponle un nombre para reconocerla en el historial.'
  for (const { id, field, value } of draft.conditions) {
    if (RULE_FIELDS[field].kind === 'number') {
      if (parseAmount(value) == null) errors[id] = 'Escribe un número, por ejemplo 1000.'
    } else if (!value.trim()) errors[id] = 'Escribe un valor.'
  }
  if (draft.action_type === 'webhook' && !/^https?:\/\/[^\s/]+/i.test(draft.webhook_url.trim())) {
    errors.webhook_url = 'Escribe una URL que empiece por https:// o http://.'
  }
  return errors
}

export function toRuleInput(draft: RuleDraft, rule?: Rule): RuleInput {
  const toValue = ({ field, value }: DraftCondition): RuleCondition['value'] => {
    const { kind } = RULE_FIELDS[field]
    if (kind === 'number') return parseAmount(value) ?? 0
    return kind === 'boolean' ? value === 'true' : value.trim()
  }
  return {
    name: draft.name.trim(),
    description: rule?.description ?? null,
    is_active: rule?.is_active ?? true,
    match_mode: draft.match_mode,
    conditions: draft.conditions.map((condition) => ({
      field: condition.field,
      operator: condition.operator,
      value: toValue(condition),
    })),
    action_type: draft.action_type,
    webhook_url: draft.action_type === 'webhook' ? draft.webhook_url.trim() : null,
  }
}

export function describeCondition({ field, operator, value }: RuleCondition): string {
  const { label, kind } = RULE_FIELDS[field]
  const name = label.replace(/ \(.*\)/, '')
  if (kind === 'boolean') {
    return (value === true) === (operator === 'eq') ? name : 'No necesita revisión'
  }
  const text =
    kind === 'type'
      ? (TYPE_LABELS[value as keyof typeof TYPE_LABELS] ?? String(value))
      : typeof value === 'number'
        ? value.toLocaleString('es-ES', { useGrouping: 'always' })
        : String(value)
  return `${name} ${OPERATOR_LABELS[operator]} ${text}`
}
