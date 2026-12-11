import { Check, Languages } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import KioskShell from '../components/KioskShell'
import { useKiosk } from '../context/KioskContext'
import type { OCRLanguage } from '../types/api'

const languages: { code: OCRLanguage; name: string; native: string }[] = [
  { code: 'en', name: 'English', native: 'English' },
  { code: 'ta', name: 'Tamil', native: 'தமிழ்' },
  { code: 'hi', name: 'Hindi', native: 'हिन्दी' },
]

export default function LanguagePage() {
  const navigate = useNavigate()
  const { language, setLanguage } = useKiosk()
  return <KioskShell step={0} onBack={() => navigate('/')}>
    <section className="content-card mx-auto max-w-3xl">
      <span className="icon-chip"><Languages size={20} /></span>
      <p className="eyebrow mt-6">STEP 1 · PREFERRED LANGUAGE</p>
      <h1 className="section-title">Choose your language</h1>
      <p className="section-copy">We’ll use this to recognize the text in your document.</p>
      <div className="mt-8 grid gap-3 sm:grid-cols-3">
        {languages.map(item => <button key={item.code} onClick={() => setLanguage(item.code)} className={`language-card ${language === item.code ? 'language-selected' : ''}`} aria-pressed={language === item.code}>
          <span className="text-2xl font-semibold">{item.native}</span><span className="mt-3 text-sm text-slate-600">{item.name}</span>{language === item.code && <Check className="absolute right-4 top-4 text-emerald-800" size={18} />}
        </button>)}
      </div>
      <button className="primary-button mt-8 w-full sm:w-auto" onClick={() => navigate('/document')}>Continue</button>
    </section>
  </KioskShell>
}
