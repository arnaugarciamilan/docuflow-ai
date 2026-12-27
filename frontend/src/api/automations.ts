import type { AutomationLog, Rule, RuleInput } from '../types/api'
import { request, sendJson, toQuery } from './client'

const RULES = '/api/automations/rules'

export const listRules = () => request<Rule[]>(RULES)
export const createRule = (rule: RuleInput) => sendJson<Rule>(RULES, 'POST', rule)
export const replaceRule = (id: string, rule: RuleInput) =>
  sendJson<Rule>(`${RULES}/${id}`, 'PUT', rule)
export const toggleRule = (id: string, isActive: boolean) =>
  sendJson<Rule>(`${RULES}/${id}`, 'PATCH', { is_active: isActive })
export const deleteRule = (id: string) => request<void>(`${RULES}/${id}`, { method: 'DELETE' })
export const testRule = (id: string) =>
  request<AutomationLog>(`${RULES}/${id}/test`, { method: 'POST' })

export const listLogs = (limit: number) =>
  request<{ items: AutomationLog[]; total: number }>(`/api/automations/logs${toQuery({ limit })}`)
