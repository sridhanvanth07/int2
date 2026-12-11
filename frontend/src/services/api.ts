import type { DocumentSession, OCRLanguage, ReviewState } from '../types/api'

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '')

export class ApiError extends Error {
  public readonly status: number
  public readonly code: string

  constructor(
    message: string,
    status: number,
    code: string,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

async function parseError(response: Response): Promise<ApiError> {
  let code = 'request_failed'
  let message = 'We could not complete that request. Please try again.'
  try {
    const body = (await response.json()) as { error?: { code?: unknown; message?: unknown } }
    if (typeof body.error?.code === 'string') code = body.error.code
    if (typeof body.error?.message === 'string') message = body.error.message
  } catch {
    // Keep a safe, actionable message when an intermediary returns non-JSON.
  }
  if (response.status === 410) message = 'This kiosk session has expired. Please start again.'
  if (response.status === 503 || response.status === 504) {
    message = 'The document service is temporarily unavailable. Please try again shortly.'
  }
  return new ApiError(message, response.status, code)
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      cache: 'no-store',
      headers: { ...(init.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }), ...init.headers },
    })
  } catch {
    throw new ApiError('Cannot reach the document service. Check the kiosk connection and try again.', 0, 'network_error')
  }
  if (!response.ok) throw await parseError(response)
  return (await response.json()) as T
}

export async function ingestDocument(file: File): Promise<DocumentSession> {
  const form = new FormData()
  form.append('upload', file, file.name)
  return request<DocumentSession>('/api/documents/ingest', { method: 'POST', body: form })
}

export function createReview(sessionId: string, language: OCRLanguage): Promise<ReviewState> {
  return request<ReviewState>(`/api/reviews/${encodeURIComponent(sessionId)}`, {
    method: 'POST',
    body: JSON.stringify({ language }),
  })
}

export function getReview(sessionId: string): Promise<ReviewState> {
  return request<ReviewState>(`/api/reviews/${encodeURIComponent(sessionId)}`)
}

export function updateReview(
  sessionId: string,
  updates: { field_id: string; value?: string | null; reviewed?: boolean }[],
): Promise<ReviewState> {
  return request<ReviewState>(`/api/reviews/${encodeURIComponent(sessionId)}`, {
    method: 'PATCH',
    body: JSON.stringify({ updates }),
  })
}

export function confirmReview(sessionId: string): Promise<ReviewState> {
  return request<ReviewState>(`/api/reviews/${encodeURIComponent(sessionId)}/confirm`, {
    method: 'POST',
    body: JSON.stringify({ confirmed: true }),
  })
}

export async function downloadReviewPdf(sessionId: string): Promise<Blob> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}/api/reviews/${encodeURIComponent(sessionId)}/pdf`, {
      method: 'POST',
      cache: 'no-store',
    })
  } catch {
    throw new ApiError('Cannot reach the document service. Check the kiosk connection and try again.', 0, 'network_error')
  }
  if (!response.ok) throw await parseError(response)
  return response.blob()
}
