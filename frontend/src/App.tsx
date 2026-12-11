import { Route, Routes } from 'react-router-dom'
import { KioskProvider } from './context/KioskContext'
import WelcomePage from './pages/WelcomePage'
import LanguagePage from './pages/LanguagePage'
import SubmissionPage from './pages/SubmissionPage'
import PreviewPage from './pages/PreviewPage'
import ReviewPage from './pages/ReviewPage'
import CompletePage from './pages/CompletePage'

export default function App() {
  return (
    <KioskProvider>
      <Routes>
        <Route path="/" element={<WelcomePage />} />
        <Route path="/language" element={<LanguagePage />} />
        <Route path="/document" element={<SubmissionPage />} />
        <Route path="/preview" element={<PreviewPage />} />
        <Route path="/review" element={<ReviewPage />} />
        <Route path="/complete" element={<CompletePage />} />
        <Route path="*" element={<WelcomePage />} />
      </Routes>
    </KioskProvider>
  )
}
