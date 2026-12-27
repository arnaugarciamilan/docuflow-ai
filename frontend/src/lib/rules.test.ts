import { expect, it } from 'vitest'
import type { Rule } from '../types/api'
import { describeCondition, newCondition, toDraft, toRuleInput, validateDraft } from './rules'

const rule: Rule = {
  id: 'r1',
  name: 'Altas',
  description: 'nota',
  is_active: false,
  match_mode: 'any',
  conditions: [
    { field: 'amount', operator: 'gt', value: 1000.5 },
    { field: 'needs_review', operator: 'eq', value: true },
    { field: 'document_type', operator: 'eq', value: 'factura' },
  ],
  action_type: 'webhook',
  webhook_url: 'https://ejemplo.com/hook',
  last_triggered_at: null,
  created_at: '',
  updated_at: '',
}

it('editar sin cambios conserva la regla', () => {
  const { id: _id, last_triggered_at: _l, created_at: _c, updated_at: _u, ...input } = rule
  expect(validateDraft(toDraft(rule))).toEqual({})
  expect(toRuleInput(toDraft(rule), rule)).toEqual(input)
})

it('señala cada dato que falta', () => {
  const draft = toDraft()
  const amount = draft.conditions[1]!
  expect(Object.keys(validateDraft(draft))).toEqual(['name', amount.id, 'webhook_url'])
  expect(validateDraft({ ...draft, action_type: 'internal_test' }).webhook_url).toBeUndefined()
})

it('una condición nueva usa un operador válido para su campo', () => {
  expect(newCondition('entity_name')).toMatchObject({ operator: 'eq', value: '' })
  expect(newCondition('needs_review')).toMatchObject({ operator: 'eq', value: 'true' })
})

it('describe las condiciones con frases', () => {
  expect(rule.conditions.map(describeCondition)).toEqual([
    'Importe total es mayor que 1.000,5',
    'Necesita revisión',
    'Tipo de documento es igual a Factura',
  ])
})
