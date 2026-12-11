import { ArrowRight, FileCheck2, ShieldCheck, Sparkles } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

export default function WelcomePage() {
  const navigate = useNavigate()
  return <main className="welcome-bg flex min-h-screen items-center px-5 py-10 text-slate-900">
    <section className="mx-auto grid w-full max-w-6xl items-center gap-12 lg:grid-cols-[1.1fr_.9fr]">
      <div className="max-w-2xl">
        <span className="eyebrow"><span className="size-2 rounded-full bg-emerald-500" /> SECURE DOCUMENT ASSISTANCE</span>
        <h1 className="mt-7 text-5xl font-semibold leading-[1.06] tracking-tight sm:text-6xl">Your documents,<br /><span className="text-emerald-800">made simpler.</span></h1>
        <p className="mt-6 max-w-xl text-lg leading-8 text-slate-600">Share a document, review the information we find, and confirm it before creating a fresh PDF.</p>
        <button className="primary-button mt-9 min-h-14 px-7 text-base" onClick={() => navigate('/language')}>Begin <ArrowRight size={19} /></button>
        <p className="mt-4 text-sm text-slate-500">You stay in control. Nothing is finalized without your review.</p>
      </div>
      <div className="relative mx-auto w-full max-w-md">
        <div className="absolute -inset-6 rounded-[2.5rem] bg-emerald-100/70 blur-2xl" />
        <div className="relative overflow-hidden rounded-[2rem] border border-white bg-white p-8 shadow-xl shadow-emerald-950/10">
          <div className="flex items-center justify-between"><span className="grid size-12 place-items-center rounded-2xl bg-emerald-900 text-white"><FileCheck2 /></span><span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800">YOUR REVIEW</span></div>
          <div className="mt-10 space-y-4">
            <div className="rounded-2xl border border-slate-200 p-5"><div className="flex items-center justify-between"><span className="text-xs font-medium uppercase tracking-wider text-slate-500">Information found</span><Sparkles size={16} className="text-emerald-700" /></div><div className="mt-4 h-3 w-3/4 rounded-full bg-slate-200" /><div className="mt-3 h-3 w-1/2 rounded-full bg-slate-100" /></div>
            <div className="flex items-center gap-3 rounded-2xl bg-[#f3f7f5] p-4"><ShieldCheck className="shrink-0 text-emerald-800" /><p className="text-sm leading-6 text-slate-600">Review every detail and confirm before anything is generated.</p></div>
          </div>
        </div>
      </div>
    </section>
  </main>
}
