import { useCallback, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import MatchPreview from './MatchPreview.jsx'
import RecruiterDashboard from './RecruiterDashboard.jsx'
import RecruiterSignIn from './RecruiterSignIn.jsx'
import './styles.css'

function App() {
  const [apiStatus, setApiStatus] = useState('Checking API…')
  const [dashboardOpen, setDashboardOpen] = useState(false)
  const [recruiter, setRecruiter] = useState(undefined)
  const [sessionError, setSessionError] = useState('')
  const [signInOpen, setSignInOpen] = useState(false)
  const [signingOut, setSigningOut] = useState(false)
  const [draftVersion, setDraftVersion] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    async function checkHealth() {
      try {
        const response = await fetch('/health', { signal: controller.signal })
        if (!response.ok) throw new Error('Health request failed')
        const { status } = await response.json()
        setApiStatus(status === 'ok' ? 'API online' : 'API unavailable')
      } catch {
        if (!controller.signal.aborted) setApiStatus('API unavailable')
      }
    }

    checkHealth()
    return () => controller.abort()
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    async function restoreSession() {
      try {
        const response = await fetch('/api/auth/session', { signal: controller.signal })
        if (response.status === 401) {
          setRecruiter(null)
          return
        }
        if (!response.ok) throw new Error('Session check failed')
        setRecruiter(await response.json())
      } catch {
        if (!controller.signal.aborted) {
          setSessionError('Could not check recruiter sign-in. You can try signing in again.')
          setRecruiter(null)
        }
      }
    }
    restoreSession()
    return () => controller.abort()
  }, [])

  const sessionExpired = useCallback(() => {
    setRecruiter(null)
    setDraftVersion(value => value + 1)
    setSessionError('Your recruiter session ended. Sign in again.')
    setSignInOpen(true)
  }, [])

  useEffect(() => {
    if (!recruiter) return undefined
    const timer = setTimeout(sessionExpired, Math.max(0, Date.parse(recruiter.expires_at) - Date.now()))
    return () => clearTimeout(timer)
  }, [recruiter, sessionExpired])

  async function signOut() {
    setSigningOut(true)
    setSessionError('')
    try {
      const response = await fetch('/api/auth/sign-out', {
        method: 'POST',
        headers: { 'X-TalentMatch-Request': '1' },
      })
      if (!response.ok) throw new Error('Sign-out failed')
      setRecruiter(null)
      setDraftVersion(value => value + 1)
    } catch {
      setSessionError('Could not sign out. Try again.')
    } finally {
      setSigningOut(false)
    }
  }

  return (
    <main>
      <h1>TalentMatch AI</h1>
      <p>Recruitment and candidate matching</p>
      <p className="status" role="status">{apiStatus}</p>
      {recruiter ? (
        <div className="dashboard-controls account-controls">
          <span>Signed in as <strong>{recruiter.username}</strong></span>
          <button type="button" disabled={signingOut} onClick={signOut}>Sign out</button>
        </div>
      ) : recruiter === null && !dashboardOpen && (
        <button type="button" onClick={() => setSignInOpen(!signInOpen)}>
          {signInOpen ? 'Close sign-in' : 'Recruiter sign-in'}
        </button>
      )}
      {sessionError && <p role="alert">{sessionError}</p>}
      <nav aria-label="TalentMatch workspace" className="dashboard-controls">
        <button type="button" aria-pressed={!dashboardOpen} onClick={() => setDashboardOpen(false)}>Match preview</button>
        <button type="button" aria-pressed={dashboardOpen} onClick={() => setDashboardOpen(true)}>Recruiter dashboard</button>
      </nav>
      {!recruiter && (dashboardOpen || signInOpen) && (
        recruiter === undefined ? <p role="status">Checking recruiter session…</p> :
          <RecruiterSignIn onSignedIn={account => {
            setRecruiter(account)
            setSessionError('')
            setSignInOpen(false)
          }} />
      )}
      <div hidden={dashboardOpen}>
        <MatchPreview key={draftVersion} recruiter={recruiter} onUnauthorized={sessionExpired}
          openSignIn={() => setSignInOpen(true)} />
      </div>
      {dashboardOpen && recruiter && <RecruiterDashboard onUnauthorized={sessionExpired} />}
    </main>
  )
}

createRoot(document.getElementById('root')).render(<App />)
