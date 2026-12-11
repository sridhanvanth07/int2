import type { ReactNode } from 'react'
import { ArrowLeft, Landmark, RotateCcw } from 'lucide-react'

const steps = ['Language', 'Document', 'Review', 'Finish']

export default function KioskShell({
  children,
  step,
  onBack,
  onReset,
  resetLabel = 'Start over',
}: {
  children: ReactNode
  step: number
  onBack?: () => void
  onReset?: () => void
  resetLabel?: string
}) {
  return (
    <div className="min-h-screen bg-[#f5f7f8] text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-4 sm:px-8">
          <div className="flex items-center gap-3">
            <span className="grid size-11 place-items-center rounded-2xl bg-emerald-900 text-white"><Landmark size={21} /></span>
            <div><p className="font-bold leading-tight">Interactive Kiosk</p><p className="text-xs text-slate-500">Your guided document experience</p></div>
          </div>
          <div className="flex items-center gap-2">
            {onBack && <button className="quiet-button" onClick={onBack}><ArrowLeft size={17} /> Back</button>}
            {onReset && <button className="quiet-button" onClick={onReset}><RotateCcw size={16} /> {resetLabel}</button>}
          </div>
        </div>
      </header>
      <div className="mx-auto max-w-6xl px-5 pt-6 sm:px-8">
        <nav aria-label="Progress" className="mx-auto mb-8 flex max-w-3xl items-center">
          {steps.map((label, index) => {
            const complete = index < step
            const current = index === step
            return <div key={label} className="flex flex-1 items-center last:flex-none">
              <div className="flex items-center gap-2"><span className={`step-dot ${complete ? 'step-complete' : current ? 'step-current' : ''}`}>{complete ? '✓' : index + 1}</span><span className={`hidden text-xs sm:inline ${current ? 'font-semibold text-slate-900' : 'text-slate-500'}`}>{label}</span></div>
              {index < steps.length - 1 && <span className={`mx-3 h-px flex-1 ${complete ? 'bg-emerald-700' : 'bg-slate-200'}`} />}
            </div>
          })}
        </nav>
        {children}
      </div>
      <footer className="mx-auto mt-12 max-w-6xl px-5 pb-6 text-center text-xs text-slate-500 sm:px-8">Your document is processed for this session and is not saved in this browser.</footer>
    </div>
  )
}
