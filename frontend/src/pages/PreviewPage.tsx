import { useEffect, useState } from 'react'
import { ArrowLeft, FileText, LoaderCircle, RotateCcw, ShieldCheck } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import KioskShell from '../components/KioskShell'
import { useKiosk } from '../context/KioskContext'
import { ApiError, createReview, ingestDocument } from '../services/api'

export default function PreviewPage() {
  const navigate = useNavigate()
  const { file, language, session, setSession, setReview, reset } = useKiosk()
  const [previewUrl, setPreviewUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!file || file.type === 'application/pdf') { setPreviewUrl(''); return }
    const url = URL.createObjectURL(file)
    setPreviewUrl(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  async function processDocument() {
    if (!file || busy) return
    setBusy(true)
    setError('')
    try {
      const activeSession = session ?? await ingestDocument(file)
      if (!session) setSession(activeSession)
      const review = await createReview(activeSession.session_id, language)
      setReview(review)
      navigate('/review')
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 410) {
        reset()
        navigate('/')
        return
      }
      setError(cause instanceof Error ? cause.message : 'The document could not be processed. Please try again.')
    } finally { setBusy(false) }
  }

  if (!file) return <KioskShell step={1} onBack={() => navigate('/document')}><section className="content-card mx-auto max-w-2xl"><h1 className="section-title">No document selected</h1><p className="section-copy">Choose an upload or take a picture to continue.</p><button className="primary-button mt-6" onClick={() => navigate('/document')}>Choose a document</button></section></KioskShell>

  return <KioskShell step={1} onBack={() => navigate('/document')}>
    <section className="content-card mx-auto max-w-4xl">
      <p className="eyebrow">DOCUMENT PREVIEW</p><h1 className="section-title">Check your document</h1>
      <p className="section-copy">Make sure this is the right file and the page is readable before you continue.</p>
      <div className="mt-7 grid gap-6 md:grid-cols-[1fr_260px]">
        <div className="preview-pane">
          {previewUrl ? <img src={previewUrl} alt="Selected document preview" /> : <div className="flex flex-col items-center gap-3 text-slate-600"><FileText size={44} className="text-emerald-800" /><span>PDF document selected</span><span className="text-xs">Preview is not available here</span></div>}
        </div>
        <aside className="flex flex-col">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Selected file</p>
          <p className="mt-2 break-all font-semibold">{file.name}</p>
          <p className="mt-1 text-sm text-slate-500">{(file.size / (1024 * 1024)).toFixed(2)} MB · {file.type || 'Image document'}</p>
          <div className="mt-6 rounded-2xl bg-[#f3f7f5] p-4"><p className="flex items-center gap-2 text-sm font-semibold"><ShieldCheck size={17} className="text-emerald-800" /> You review first</p><p className="mt-2 text-sm leading-6 text-slate-600">We’ll show the information found so you can check and correct it.</p></div>
          <button className="secondary-button mt-5" disabled={busy} onClick={() => navigate('/document')}><RotateCcw size={17} /> Choose another</button>
        </aside>
      </div>
      {error && <div className="alert-box mt-5" role="alert"><p>{error}</p><button className="mt-2 text-sm font-semibold underline" onClick={() => void processDocument()}>Retry processing</button></div>}
      {busy && <div className="mt-6 flex items-center gap-3 rounded-2xl bg-emerald-50 p-4 text-emerald-900" role="status"><LoaderCircle className="animate-spin" size={20} /><div><p className="font-semibold">Reading your document</p><p className="mt-1 text-sm">This can take a little while. Please keep this screen open.</p></div></div>}
      <div className="mt-7 flex flex-col-reverse justify-between gap-3 sm:flex-row"><button className="quiet-button justify-center" disabled={busy} onClick={() => navigate('/document')}><ArrowLeft size={16} /> Back</button><button className="primary-button justify-center" disabled={busy} onClick={() => void processDocument()}>{busy ? 'Processing…' : session ? 'Retry processing' : 'Submit and review'}</button></div>
    </section>
  </KioskShell>
}
