import { Stats, EditEvent } from './types'

export const API_BASE =
  import.meta.env.VITE_API_BASE ?? 'http://localhost:8000'

// WebSocket base derived from API_BASE (http->ws, https->wss).
export const WS_BASE = API_BASE.replace(/^http(s?):\/\//, (_m: string, s: string) => `ws${s}://`)

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  })
  if (!res.ok) throw new Error(`POST ${path} failed: ${res.status}`)
  return res.json()
}

export function fetchStats(): Promise<Stats> {
  return json<Stats>('/stats')
}

export function fetchHealth(): Promise<any> {
  return json<any>('/health')
}

export function pulseSummary(events: EditEvent[]): Promise<{ summary: string }> {
  return json<{ summary: string }>('/ai/summary', {
    method: 'POST',
    body: JSON.stringify({ events }),
  })
}

export function vandalismFlag(edit: EditEvent): Promise<{ flagged: boolean; reason: string }> {
  return json<{ flagged: boolean; reason: string }>('/ai/vandalism', {
    method: 'POST',
    body: JSON.stringify({ edit }),
  })
}

export type { Stats, EditEvent }
