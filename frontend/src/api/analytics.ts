import type { AgentAnswer, ChatMessage, Dashboard } from '../types/api'
import { request, sendJson } from './client'

export const getDashboard = () => request<Dashboard>('/api/analytics/dashboard')

export const askAgent = (message: string, history: ChatMessage[]) =>
  sendJson<AgentAnswer>('/api/agent/chat', 'POST', { message, history })
