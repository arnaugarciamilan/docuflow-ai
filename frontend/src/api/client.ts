const API_URL = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')

export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export function apiUrl(path: string): string {
  return `${API_URL}${path}`
}

/** Convierte un objeto en query string y omite los valores vacíos. */
export function toQuery(params: object): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== '' && value !== null && value !== undefined) query.set(key, String(value))
  }
  const text = query.toString()
  return text && `?${text}`
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(apiUrl(path), init)
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError('No hay conexión con el servidor. Comprueba que el backend está activo.', 0)
  }
  if (!response.ok) throw new ApiError(await readError(response), response.status)
  return (response.status === 204 ? undefined : await response.json()) as T
}

export function sendJson<T>(path: string, method: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

/** FastAPI devuelve `detail` como texto o como lista de errores de validación. */
async function readError(response: Response): Promise<string> {
  const body: unknown = await response.json().catch(() => null)
  const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : null
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const first = detail[0] as { loc?: unknown[]; msg?: string } | undefined
    if (first?.msg) return `${String(first.loc?.at(-1) ?? 'Datos')}: ${first.msg}`
  }
  // El proxy de Vite responde 500 o 502 sin cuerpo cuando el backend está parado.
  if (response.status >= 500)
    return 'El servidor no responde. Comprueba que el backend está activo.'
  return `La petición ha fallado (${response.status}).`
}
