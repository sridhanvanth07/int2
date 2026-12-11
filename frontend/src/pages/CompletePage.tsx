import { useEffect, useState } from 'react'
import { CheckCircle2, Download, LoaderCircle, ShieldCheck } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import KioskShell from '../components/KioskShell'
import { useKiosk } from '../context/KioskContext'
import { ApiError, downloadReviewPdf } from '../services/api'

export default function CompletePage() {
  const navigate = useNavigate()
  const { session, review, reset } = useKiosk()
  const [busy, setBusy] = useState(false)
  const [downloaded, setDownloaded] = useState(false)
  const [error, setError] = useState('')
  const [objectUrl, setObjectUrl] = useState('')

  useEffect(() => () => { if (objectUrl) URL.revokeObjectURL(objectUrl) }, [objectUrl])

  async function generatePdf() {
    if (!session || !review?.confirmed || busy) return
    setBusy(true)
    setError('')
    try {
      const blob = await downloadReviewPdf(session.session_id)
      const url = URL.createObjectURL(blob)
      setObjectUrl(current => { if (current) URL.revokeObjectURL(current); return url })
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = 'confirmed-information.pdf'
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      setDownloaded(true)
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 410) { reset(); navigate('/'); return }
      setError(cause instanceof Error ? cause.message : 'The PDF could not be generated. Please try again.')
    } finally { setBusy(false) }
  }

  function finish() {
    if (window.confirm('Finish and clear this kiosk session from the screen?')) {
      if (objectUrl) URL.revokeObjectURL(objectUrl)
      reset()
      navigate('/')
    }
  }

  if (!session || !review?.confirmed) return <KioskShell step={3}><section className="content-card mx-auto max-w-2xl"><h1 className="section-title">Confirmation required</h1><p className="section-copy">Review and confirm your information before generating a PDF.</p><button className="primary-button mt-6" onClick={() => navigate(session ? '/review' : '/')}>Continue</button></section></KioskShell>

  return <KioskShell step={3}>
    <section className="content-card mx-auto max-w-2xl text-center">
      <span className="mx-auto grid size-16 place-items-center rounded-full bg-emerald-100 text-emerald-800"><CheckCircle2 size={32} /></span>
      <p className="eyebrow mt-6">STEP 4 · COMPLETE</p><h1 className="section-title">Your information is confirmed</h1>
      <p className="section-copy mx-auto">Generate a fresh PDF with the information you reviewed. The download starts only after the document service succeeds.</p>
      <div className="mt-7 rounded-2xl bg-[#f3f7f5] p-5 text-left"><p className="flex items-center gap-2 font-semibold"><ShieldCheck size={18} className="text-emerald-800" /> Confirmation recorded</p><p className="mt-2 text-sm text-slate-600">{review.fields.length} reviewed {review.fields.length === 1 ? 'item' : 'items'} · {review.confirmed_at ? new Date(review.confirmed_at).toLocaleString() : 'Confirmed'}</p></div>
      {error && <p className="alert-box mt-5 text-left" role="alert">{error}</p>}
      {downloaded && <p className="mt-5 text-sm font-medium text-emerald-800" role="status">Your PDF download has started.</p>}
      <div className="mt-7 flex flex-col justify-center gap-3 sm:flex-row"><button className="primary-button justify-center" disabled={busy} onClick={() => void generatePdf()}>{busy ? <LoaderCircle size={18} className="animate-spin" /> : <Download size={18} />}{busy ? 'Preparing PDF…' : downloaded ? 'Download again' : 'Generate and download PDF'}</button><button className="secondary-button justify-center" onClick={finish}>Finish session</button></div>
      <p className="mt-5 text-xs leading-5 text-slate-500">For your privacy, finish when you’re done. Temporary session data expires automatically.</p>
    </section>
  </KioskShell>
}
