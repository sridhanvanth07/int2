import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import type { ReviewState } from '../types/api'

const session = {
  document_id: 'doc-1', session_id: 'opaque-session-id', document_type: 'image', file_format: 'png',
  file_size_bytes: 24, page_count: 1, pdf_metadata_available: null, processing_status: 'ready', pages: [],
  created_at: '2026-01-01T00:00:00Z', expires_at: '2026-01-01T00:30:00Z',
}
const initialReview = {
  session_id: session.session_id, document_id: session.document_id, extraction_status: 'complete', ambiguities: [],
  confirmed: false, created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z', confirmed_at: null,
  fields: [{
    field_id: 'field-1', semantic_key: 'person name', original_label: 'Name', original_value: 'Sam Example', current_value: 'Sam Example',
    value_origin: 'extraction', corrected: false, missing_value: false, reviewed: false, extraction_status: 'extracted',
    evidence_status: 'supported', source_region_ids: ['region-1'], evidence_references: [{ region_id: 'region-1', page_number: 1 }],
    candidates: [], ambiguity: null, evidence_issues: [],
  }],
}

function response(body: unknown, status = 200) { return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }) }
function launch() { return render(<MemoryRouter><App /></MemoryRouter>) }
async function reachDocument(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole('button', { name: 'Begin' }))
  await user.click(screen.getByRole('button', { name: /Continue/ }))
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'mediaDevices')
})

describe('kiosk workflow', () => {
  it('takes the upload route through preview, correction, review, confirmation, and PDF download', async () => {
    const user = userEvent.setup()
    let current = structuredClone(initialReview) as ReviewState
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/api/documents/ingest')) return response(session, 201)
      if (url.endsWith('/api/reviews/opaque-session-id/pdf')) return new Response(new Blob(['%PDF synthetic'], { type: 'application/pdf' }), { status: 200 })
      if (url.endsWith('/confirm')) { current = { ...current, confirmed: true, confirmed_at: '2026-01-01T00:01:00Z' }; return response(current) }
      if (init?.method === 'PATCH') {
        const body = JSON.parse(init.body as string) as { updates: { value?: string | null; reviewed?: boolean }[] }
        const change = body.updates[0]
        current = { ...current, fields: current.fields.map(field => ({ ...field, current_value: change.value === undefined ? field.current_value : change.value, corrected: change.value !== undefined && change.value !== field.original_value, value_origin: change.value !== undefined && change.value !== field.original_value ? 'customer_correction' : field.value_origin, missing_value: change.value === null || (change.value !== undefined && change.value.trim() === '') ? true : field.missing_value, reviewed: change.reviewed ?? field.reviewed })) }
        return response(current)
      }
      return response(current)
    })
    vi.stubGlobal('fetch', fetchMock)
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:pdf')
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

    launch()
    await reachDocument(user)
    await user.click(screen.getByRole('button', { name: /Upload a document/ }))
    await user.upload(screen.getByLabelText('Choose a document'), new File(['printed text'], 'sample.png', { type: 'image/png' }))
    expect(await screen.findByRole('heading', { name: 'Check your document' })).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'Submit and review' }))
    expect(await screen.findByRole('heading', { name: 'Review the information' })).toBeTruthy()
    expect(screen.getByRole('button', { name: /Confirm information/ })).toHaveProperty('disabled', true)

    const value = screen.getByLabelText('Current value')
    await user.clear(value)
    await user.type(value, 'S. Example')
    await user.click(screen.getByRole('button', { name: 'Save correction' }))
    expect(await screen.findByText('Corrected by you')).toBeTruthy()
    expect(document.body.textContent).toContain('Original extracted value: Sam Example')
    await user.click(screen.getByRole('button', { name: 'Mark reviewed' }))
    await waitFor(() => expect(screen.getByRole('button', { name: /Confirm information/ })).toHaveProperty('disabled', false))
    await waitFor(() => expect(value).toHaveProperty('disabled', false))
    await user.clear(value)
    await user.type(value, 'S. Example!')
    expect(screen.getByRole('button', { name: /Confirm information/ })).toHaveProperty('disabled', true)
    await user.click(screen.getByRole('button', { name: 'Save correction' }))
    await user.click(await screen.findByRole('button', { name: 'Mark reviewed' }))
    await waitFor(() => expect(screen.getByRole('button', { name: /Confirm information/ })).toHaveProperty('disabled', false))
    await user.click(screen.getByRole('button', { name: /Confirm information/ }))
    expect(await screen.findByRole('heading', { name: 'Your information is confirmed' })).toBeTruthy()
    await user.click(screen.getByRole('button', { name: /Generate and download PDF/ }))
    expect((await screen.findByRole('status')).textContent).toContain('Your PDF download has started.')
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    await user.click(screen.getByRole('button', { name: 'Finish session' }))
    expect(await screen.findByRole('heading', { name: /Your documents/ })).toBeTruthy()
    const upload = fetchMock.mock.calls.find(call => String(call[0]).endsWith('/api/documents/ingest'))
    expect(upload).toBeTruthy()
    expect((upload![1]?.body as FormData).get('upload')).toBeInstanceOf(File)
  })

  it('requests camera permission only after camera selection and releases the stream on exit', async () => {
    const user = userEvent.setup()
    const stop = vi.fn()
    const getUserMedia = vi.fn().mockResolvedValue({ getTracks: () => [{ stop }] })
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia } })
    launch()
    await reachDocument(user)
    expect(getUserMedia).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: /Use the camera/ }))
    await waitFor(() => expect(getUserMedia).toHaveBeenCalledTimes(1))
    await user.click(screen.getByRole('button', { name: 'Back' }))
    expect(await screen.findByRole('heading', { name: 'Add your document' })).toBeTruthy()
    expect(stop).toHaveBeenCalled()
  })

  it('shows camera permission denial with an upload fallback', async () => {
    const user = userEvent.setup()
    const denied = Object.assign(new Error('denied'), { name: 'NotAllowedError' })
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn().mockRejectedValue(denied) } })
    launch()
    await reachDocument(user)
    await user.click(screen.getByRole('button', { name: /Use the camera/ }))
    expect(await screen.findByText(/Camera permission was not granted/)).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Choose upload instead' })).toBeTruthy()
  })

  it('captures a camera image and sends it to the shared preview flow', async () => {
    const user = userEvent.setup()
    const stop = vi.fn()
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop }] }) } })
    Object.defineProperty(HTMLVideoElement.prototype, 'videoWidth', { configurable: true, get: () => 640 })
    Object.defineProperty(HTMLVideoElement.prototype, 'videoHeight', { configurable: true, get: () => 480 })
    Object.defineProperty(HTMLMediaElement.prototype, 'srcObject', { configurable: true, get() { return null }, set(_value) {} })
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ drawImage: vi.fn() } as unknown as CanvasRenderingContext2D)
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(callback => callback(new Blob(['camera image'], { type: 'image/jpeg' })))
    launch()
    await reachDocument(user)
    await user.click(screen.getByRole('button', { name: /Use the camera/ }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Take photo' })).toHaveProperty('disabled', false))
    await user.click(screen.getByRole('button', { name: 'Take photo' }))
    expect(await screen.findByRole('heading', { name: 'Check your document' })).toBeTruthy()
    expect(screen.getByText(/kiosk-capture-.*\.jpg/)).toBeTruthy()
    expect(stop).toHaveBeenCalled()
  })
})
