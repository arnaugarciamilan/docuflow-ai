import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  createRule,
  deleteRule,
  listLogs,
  listRules,
  replaceRule,
  testRule,
  toggleRule,
} from '../api/automations'
import type { AutomationLog, RuleInput } from '../types/api'

export const useRules = () => useQuery({ queryKey: ['automations', 'rules'], queryFn: listRules })

export const useLogs = (limit: number) =>
  useQuery({
    queryKey: ['automations', 'logs', limit],
    queryFn: () => listLogs(limit),
    placeholderData: keepPreviousData,
    // Las reglas se disparan solas cuando entra un documento.
    refetchInterval: 5_000,
  })

function useRuleMutation<T, R>(mutationFn: (variables: T) => Promise<R>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () => client.invalidateQueries({ queryKey: ['automations'] }),
  })
}

export const useSaveRule = (id?: string) =>
  useRuleMutation((rule: RuleInput) => (id ? replaceRule(id, rule) : createRule(rule)))
export const useToggleRule = (id: string) =>
  useRuleMutation((isActive: boolean) => toggleRule(id, isActive))
export const useDeleteRule = (id: string) => useRuleMutation<void, void>(() => deleteRule(id))
export const useTestRule = (id: string) => useRuleMutation<void, AutomationLog>(() => testRule(id))
