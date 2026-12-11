import { afterEach, describe, expect, it, vi } from 'vitest'
import { confirmReview, createReview, downloadReviewPdf, getReview, ingestDocument, updateReview } from './api'

function sessionResponse() {
  return {
    document_id: 'doc-1', session_id: 'session-opaque-token', document_type: 'image', file_format: 'png',
    file_size_bytes: 100, page_count: 1, pdf_metadata_available: null, processing_status: 'ready', pages: [],
    created_at: '2026-01-01T00:00:00Z', expires_at: '2026-01-01T00:30:00Z',
  }
}

const review = {
  session_id: 'session-opaque-token', document_id: 'doc-1', extraction_status: 'complete', fields: [], ambiguities: [],
  confirmed: false, created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z', confirmed_at: null,
}

afterEach(() => vi.unstubAllGlobals())

describe('typed kiosk API', () => {
  it('sends an upload under the backend field name and uses no-store', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(sessionResponse()), { status: 201 }))
    vi.stubGlobal('fetch', fetchMock)
    await ingestDocument(new File(['image'], 'sample.png', { type: 'image/png' }))
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toContain('/api/documents/ingest')
    expect((init.body as FormData).get('upload')).toBeInstanceOf(File)
    expect((init.body as FormData).get('upload')).toMatchObject({ name: 'sample.png' })
    expect(init.cache).toBe('no-store')
  })

  it('constructs the review lifecycle requests with the backend JSON shapes', async () => {
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(new Response(JSON.stringify(review), { status: 200 })))
    vi.stubGlobal('fetch', fetchMock)
    await createReview('session-opaque-token', 'ta')
    expect(fetchMock.mock.calls[0][0]).toContain('/api/reviews/session-opaque-token')
    expect(JSON.parse((fetchMock.mock.calls[0][1] as RequestInit).body as string)).toEqual({ language: 'ta' })
    await getReview('session-opaque-token')
    await updateReview('session-opaque-token', [{ field_id: 'f-1', value: null, reviewed: false }])
    expect(JSON.parse((fetchMock.mock.calls[2][1] as RequestInit).body as string)).toEqual({ updates: [{ field_id: 'f-1', value: null, reviewed: false }] })
    await confirmReview('session-opaque-token')
    expect(JSON.parse((fetchMock.mock.calls[3][1] as RequestInit).body as string)).toEqual({ confirmed: true })
  })

  it('parses the sanitized backend error envelope and handles expiry', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { code: 'session_expired', message: 'The document session has expired.' } }), { status: 410 })))
    await expect(getReview('expired-session')).rejects.toMatchObject({ status: 410, code: 'session_expired', message: 'This kiosk session has expired. Please start again.' })
  })

  it('returns PDF data as a binary Blob', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('%PDF-1.4 synthetic', { status: 200, headers: { 'Content-Type': 'application/pdf' } })))
    const result = await downloadReviewPdf('session-opaque-token')
    expect(result.type).toBe('application/pdf')
    expect(await result.text()).toContain('%PDF-1.4')
  })
})
