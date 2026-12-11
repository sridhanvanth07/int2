import { useEffect, useRef, useState } from 'react'
import { Camera, FileUp, ImagePlus, ShieldCheck, X } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import KioskShell from '../components/KioskShell'
import { useKiosk } from '../context/KioskContext'

const ACCEPTED = '.jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf'

export default function SubmissionPage() {
  const navigate = useNavigate()
  const { setFile, reset } = useKiosk()
  const inputRef = useRef<HTMLInputElement>(null)
  const videoRef = useRef<HTMLVideoElement>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const [cameraActive, setCameraActive] = useState(false)
  const [cameraError, setCameraError] = useState('')
  const [fileError, setFileError] = useState('')

  useEffect(() => {
    if (!cameraActive) return
    let cancelled = false
    const startCamera = async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        setCameraError('Camera access is not available in this browser. You can upload an image instead.')
        return
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false })
        if (cancelled) { stream.getTracks().forEach(track => track.stop()); return }
        streamRef.current = stream
        if (videoRef.current) videoRef.current.srcObject = stream
      } catch (error) {
        const name = error instanceof Error ? error.name : ''
        setCameraError(name === 'NotAllowedError'
          ? 'Camera permission was not granted. You can allow camera access in your browser or upload an image instead.'
          : name === 'NotFoundError'
            ? 'No camera was found on this device. You can upload an image instead.'
            : 'The camera could not be started. Please try again or upload an image.')
      }
    }
    void startCamera()
    return () => { cancelled = true; streamRef.current?.getTracks().forEach(track => track.stop()); streamRef.current = null }
  }, [cameraActive])

  function leaveCamera() { setCameraActive(false); setCameraError('') }
  function chooseFile(candidate?: File) {
    if (!candidate) return
    const valid = /\.(jpe?g|png|pdf)$/i.test(candidate.name) || ['image/jpeg', 'image/png', 'application/pdf'].includes(candidate.type)
    if (!valid) { setFileError('Choose a JPG, JPEG, PNG or PDF document.'); return }
    if (candidate.size === 0) { setFileError('That file is empty. Choose another document.'); return }
    setFileError('')
    leaveCamera()
    setFile(candidate)
    navigate('/preview')
  }
  function capture() {
    const video = videoRef.current
    if (!video || !video.videoWidth) { setCameraError('The camera is still starting. Please wait a moment and try again.'); return }
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    canvas.getContext('2d')?.drawImage(video, 0, 0)
    canvas.toBlob(blob => {
      if (!blob) { setCameraError('The image could not be captured. Please try again.'); return }
      const photo = new File([blob], `kiosk-capture-${Date.now()}.jpg`, { type: 'image/jpeg' })
      streamRef.current?.getTracks().forEach(track => track.stop())
      streamRef.current = null
      setCameraActive(false)
      setFile(photo)
      navigate('/preview')
    }, 'image/jpeg', 0.92)
  }
  function askReset() {
    if (window.confirm('Start over and clear this kiosk session? Your current document and review will be cleared.')) {
      reset()
      navigate('/')
    }
  }

  return <KioskShell step={1} onBack={() => cameraActive ? leaveCamera() : navigate('/language')} onReset={askReset}>
    <section className="content-card mx-auto max-w-4xl">
      <p className="eyebrow">STEP 2 · DOCUMENT</p>
      {cameraActive ? <>
        <h1 className="section-title">Capture your document</h1>
        <p className="section-copy">Hold the page steady and make sure the text is clear.</p>
        <div className="camera-frame mt-7">
          <video ref={videoRef} autoPlay playsInline muted aria-label="Live camera preview" />
          {cameraError && <div className="camera-message" role="alert"><p>{cameraError}</p><button className="quiet-button mt-3" onClick={leaveCamera}><X size={16} /> Close camera</button></div>}
        </div>
        <div className="mt-5 flex flex-wrap gap-3"><button className="primary-button" onClick={capture} disabled={!!cameraError}><Camera size={18} /> Take photo</button><button className="secondary-button" onClick={leaveCamera}>Choose upload instead</button></div>
      </> : <>
        <h1 className="section-title">Add your document</h1>
        <p className="section-copy">Choose one option. Both will continue to the same preview before processing.</p>
        <div className="mt-8 grid gap-4 md:grid-cols-2">
          <button className="choice-card text-left" onClick={() => inputRef.current?.click()}>
            <span className="icon-chip"><FileUp size={21} /></span><h2 className="mt-5 text-lg font-semibold">Upload a document</h2><p className="mt-2 text-sm leading-6 text-slate-600">Select a JPG, JPEG, PNG or PDF from this device.</p><span className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-emerald-800">Browse files <ImagePlus size={17} /></span>
          </button>
          <button className="choice-card text-left" onClick={() => { setFile(null); setCameraError(''); setCameraActive(true) }}>
            <span className="icon-chip"><Camera size={21} /></span><h2 className="mt-5 text-lg font-semibold">Use the camera</h2><p className="mt-2 text-sm leading-6 text-slate-600">Take a clear picture of one document page.</p><span className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-emerald-800">Open camera <Camera size={17} /></span>
          </button>
        </div>
        <input ref={inputRef} className="sr-only" type="file" accept={ACCEPTED} aria-label="Choose a document" onChange={event => chooseFile(event.target.files?.[0])} />
        {fileError && <p className="mt-4 text-sm font-medium text-rose-700" role="alert">{fileError}</p>}
        <p className="mt-7 flex items-center gap-2 text-sm text-slate-500"><ShieldCheck size={17} className="text-emerald-800" /> Your file is used only for this temporary kiosk session.</p>
      </>}
    </section>
  </KioskShell>
}
