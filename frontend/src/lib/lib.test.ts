import { describe, expect, it } from 'vitest'
import type { DocumentDetail } from '../types/api'
import { formatDate, formatMoney, parseAmount } from './format'
import { fromRows, toRows } from './metadata'
import { expectedTotal, getChanges, toFormValues, validate } from './reviewForm'

const document = {
  document_type: 'factura',
  title: 'Factura',
  entity_name: 'Acme',
  document_date: '2026-12-01',
  subtotal: 1000,
  tax_amount: 210,
  amount: 1060,
  currency: 'EUR',
  category: null,
  summary: null,
  extra_metadata: { withholding_amount: 150, skills: ['SQL', 'Python'] },
} as unknown as DocumentDetail

describe('parseAmount', () => {
  it.each([
    ['1.234,56', 1234.56],
    ['1234.56', 1234.56],
    ['1.234', 1234],
    ['0.785', 0.785],
    ['-50,5 €', -50.5],
    ['', null],
    ['doce', undefined],
    ['1,2,3', undefined],
    ['12.34,5', undefined],
  ])('interpreta "%s"', (text, expected) => {
    expect(parseAmount(text)).toBe(expected)
  })
})

describe('formato', () => {
  it('acepta divisas no válidas sin fallar', () => {
    expect(formatMoney(1234.5, 'EUR')).toMatch(/^1\.234,50\s€$/)
    expect(formatMoney(10, '??')).toBe('10,00')
  })

  it('no cambia el día por la zona horaria', () => {
    expect(formatDate('2026-12-01')).toMatch(/^01 dic/)
  })
})

describe('metadatos', () => {
  it('conserva el tipo de los valores', () => {
    const rows = toRows({ years: 5, skills: ['SQL'], nested: { a: 1 } })
    rows[1]!.text = 'SQL, Python'
    rows[0]!.text = '6,5'
    expect(fromRows(rows)).toEqual({ years: 6.5, skills: ['SQL', 'Python'], nested: { a: 1 } })
  })
})

describe('formulario de revisión', () => {
  it('no detecta cambios si no se edita nada', () => {
    const values = toFormValues(document)
    expect(getChanges(values, { ...values, amount: '1.060,00' })).toEqual({})
  })

  it('envía solo lo editado y null al vaciar un campo', () => {
    const values = toFormValues(document)
    expect(getChanges(values, { ...values, entity_name: ' ', currency: 'usd' })).toEqual({
      entity_name: null,
      currency: 'USD',
    })
  })

  it('valida importes y divisa', () => {
    const values = toFormValues(document)
    expect(Object.keys(validate({ ...values, amount: 'x', currency: 'E' }))).toEqual([
      'amount',
      'currency',
    ])
  })

  it('resta la retención del total esperado', () => {
    expect(expectedTotal(toFormValues(document))).toBe(1060)
  })
})
