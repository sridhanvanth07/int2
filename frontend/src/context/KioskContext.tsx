import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'
import type { DocumentSession, OCRLanguage, ReviewState } from '../types/api'

interface KioskContextValue {
  language: OCRLanguage
  setLanguage: (language: OCRLanguage) => void
  file: File | null
  setFile: (file: File | null) => void
  session: DocumentSession | null
  setSession: (session: DocumentSession | null) => void
  review: ReviewState | null
  setReview: (review: ReviewState | null) => void
  reset: () => void
}

const KioskContext = createContext<KioskContextValue | null>(null)

export function KioskProvider({ children }: { children: ReactNode }) {
  const [language, setLanguage] = useState<OCRLanguage>('en')
  const [file, setFile] = useState<File | null>(null)
  const [session, setSession] = useState<DocumentSession | null>(null)
  const [review, setReview] = useState<ReviewState | null>(null)
  const value = useMemo<KioskContextValue>(() => ({
    language,
    setLanguage,
    file,
    setFile,
    session,
    setSession,
    review,
    setReview,
    reset: () => {
      setLanguage('en')
      setFile(null)
      setSession(null)
      setReview(null)
    },
  }), [file, language, review, session])
  return <KioskContext.Provider value={value}>{children}</KioskContext.Provider>
}

export function useKiosk() {
  const context = useContext(KioskContext)
  if (!context) throw new Error('useKiosk must be used within KioskProvider')
  return context
}
