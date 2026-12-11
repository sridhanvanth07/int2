import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, Check, CheckCircle2, ChevronRight, CircleHelp, FileCheck2, LoaderCircle, PencilLine, ShieldCheck } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import KioskShell from '../components/KioskShell'
import { useKiosk } from '../context/KioskContext'
import { ApiError, confirmReview, getReview, updateReview } from '../services/api'
import type { ReviewField } from '../types/api'

const evidenceCopy = {
  supported: 'Text found in document',
  insufficient: 'Could not fully verify in document',
  ambiguous: 'More than one interpretation is possible',
}

export default function ReviewPage() {
  const navigate = useNavigate()
  const { session, review, setReview, reset } = useKiosk()
  const [loading, setLoading] = useState(!review)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [drafts, setDrafts] = useState<Record<string, string>>({})

  useEffect(() => {
    if (!review && session) {
      let cancelled = false
      void getReview(session.session_id).then(result => { if (!cancelled) setReview(result) }).catch(cause => {
        if (!cancelled && cause instanceof ApiError && cause.status === 410) { reset(); navigate('/'); return }
        if (!cancelled) setError(cause instanceof Error ? cause.message : 'Review could not be loaded.')
      }).finally(() => { if (!cancelled) setLoading(false) })
      return () => { cancelled = true }
    }
    setLoading(false)
  }, [navigate, reset, review, session, setReview])

  useEffect(() => {
    if (review) setDrafts(Object.fromEntries(review.fields.map(field => [field.field_id, field.current_value ?? ''])))
  }, [review])

  const reviewedCount = useMemo(() => review?.fields.filter(field =>
    field.reviewed && (drafts[field.field_id] ?? '') === (field.current_value ?? ''),
  ).length ?? 0, [drafts, review])
  const allReviewed = !!review && review.fields.every(field =>
    field.reviewed && (drafts[field.field_id] ?? '') === (field.current_value ?? ''),
  )

  async function runUpdate(field: ReviewField, update: { value?: string | null; reviewed?: boolean }) {
    if (!session || saving) return
    setSaving(true)
    setError('')
    try {
      const updated = await updateReview(session.session_id, [{ field_id: field.field_id, ...update }])
      setReview(updated)
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 410) { reset(); navigate('/'); return }
      setError(cause instanceof Error ? cause.message : 'Your change could not be saved. Please try again.')
    } finally { setSaving(false) }
  }

  async function confirm() {
    if (!session || !allReviewed || saving) return
    setSaving(true)
    setError('')
    try { setReview(await confirmReview(session.session_id)); navigate('/complete') }
    catch (cause) {
      if (cause instanceof ApiError && cause.status === 410) { reset(); navigate('/'); return }
      setError(cause instanceof Error ? cause.message : 'Confirmation could not be recorded. Please try again.')
    } finally { setSaving(false) }
  }

  if (!session) return <KioskShell step={2}><section className="content-card mx-auto max-w-2xl"><h1 className="section-title">Session unavailable</h1><p className="section-copy">Start again to submit a document.</p><button className="primary-button mt-6" onClick={() => { reset(); navigate('/') }}>Start again</button></section></KioskShell>

  return <KioskShell step={2} onBack={() => navigate('/preview')} onReset={() => { if (window.confirm('Start over and clear this kiosk session?')) { reset(); navigate('/') } }}>
    <section className="content-card mx-auto max-w-4xl">
      <p className="eyebrow">STEP 3 · YOUR REVIEW</p><h1 className="section-title">Review the information</h1>
      <p className="section-copy">Check each value against your document. You can correct a value or leave it empty.</p>
      {loading && <div className="mt-8 flex items-center gap-3 text-slate-600" role="status"><LoaderCircle className="animate-spin" /> Loading your review…</div>}
      {error && <div role="alert" className="alert-box mt-6">{error}<button className="ml-2 font-semibold underline" onClick={() => { setError(''); setLoading(true); void getReview(session.session_id).then(setReview).catch(cause => { if (cause instanceof ApiError && cause.status === 410) { reset(); navigate('/'); return } setError(cause instanceof Error ? cause.message : 'Review could not be loaded.') }).finally(() => setLoading(false)) }}>Try again</button></div>}
      {!loading && review && <>
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-[#f3f7f5] px-5 py-4"><div className="flex items-center gap-3"><FileCheck2 className="text-emerald-800" /><div><p className="font-semibold">{review.fields.length ? 'Your information' : 'No information found'}</p><p className="text-sm text-slate-600">{reviewedCount} of {review.fields.length} items reviewed</p></div></div><span className="rounded-full bg-white px-3 py-1.5 text-xs font-semibold capitalize text-slate-600">{review.extraction_status.replaceAll('_', ' ')}</span></div>
        {review.ambiguities.length > 0 && <div className="alert-box mt-5"><p className="flex items-center gap-2 font-semibold"><CircleHelp size={18} /> Some details may need attention</p><ul className="mt-2 list-disc space-y-1 pl-5 text-sm">{review.ambiguities.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul></div>}
        <div className="mt-5 space-y-4">{review.fields.map(field => {
          const draft = drafts[field.field_id] ?? ''
          const changed = draft !== (field.current_value ?? '')
          return <article key={field.field_id} className={`field-card ${field.reviewed ? 'field-reviewed' : ''}`}>
            <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{field.original_label || field.semantic_key}</p>{field.original_label && <p className="mt-1 text-xs text-slate-500">{field.semantic_key}</p>}</div><span className={`status-pill ${field.reviewed ? 'status-good' : 'status-attention'}`}>{field.reviewed ? <><Check size={14} /> Reviewed</> : <><AlertTriangle size={14} /> Needs review</>}</span></div>
            {field.original_value !== null && field.corrected && <p className="mt-4 rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-600"><span className="font-medium">Original extracted value:</span> {field.original_value}</p>}
            <label className="mt-4 block text-sm font-medium" htmlFor={`field-${field.field_id}`}>Current value</label>
            <textarea id={`field-${field.field_id}`} className="value-input mt-2" rows={2} value={draft} disabled={saving} onChange={event => setDrafts(current => ({ ...current, [field.field_id]: event.target.value }))} placeholder="Leave empty if this information is not present" />
            {field.corrected && <p className="mt-2 flex items-center gap-1.5 text-xs font-medium text-amber-800"><PencilLine size={14} /> Corrected by you</p>}
            {field.candidates.length > 0 && <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm"><p className="font-semibold text-amber-950">Possible values</p><ul className="mt-1 list-disc pl-5 text-amber-900">{field.candidates.map((candidate, i) => <li key={`${candidate}-${i}`}>{candidate}</li>)}</ul></div>}
            {field.ambiguity && <p className="mt-3 text-sm text-amber-900">{field.ambiguity}</p>}
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4"><div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-slate-600"><span className="inline-flex items-center gap-1.5"><ShieldCheck size={14} className={field.evidence_status === 'supported' ? 'text-emerald-700' : 'text-amber-700'} />{evidenceCopy[field.evidence_status]}</span>{field.evidence_references.map((reference, i) => <span key={`${reference.region_id}-${i}`}>Page {reference.page_number}</span>)}</div><div className="flex gap-2">{changed && <button className="secondary-button compact-button" disabled={saving} onClick={() => void runUpdate(field, { value: draft === '' ? null : draft, reviewed: false })}>Save correction</button>}{!field.reviewed && !changed && <button className="secondary-button compact-button" disabled={saving} onClick={() => void runUpdate(field, { reviewed: true })}>Mark reviewed</button>}</div></div>
          </article>
        })}</div>
        <div className="mt-7 flex flex-col justify-between gap-4 border-t border-slate-200 pt-6 sm:flex-row sm:items-center"><div><p className="font-semibold">Ready to confirm?</p><p className="mt-1 text-sm text-slate-600">{allReviewed ? 'Confirm that you have checked this information.' : `Review all ${review.fields.length} items to continue.`}</p></div><button className="primary-button justify-center" disabled={!allReviewed || saving || review.confirmed} onClick={() => void confirm()}>{saving ? <LoaderCircle size={18} className="animate-spin" /> : <CheckCircle2 size={18} />} Confirm information <ChevronRight size={18} /></button></div>
      </>}
    </section>
  </KioskShell>
}
