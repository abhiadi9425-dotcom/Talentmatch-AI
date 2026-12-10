import { useState } from 'react'

function retryMessage(response) {
  const seconds = Number(response.headers.get('Retry-After'))
  return seconds > 0 ? `Too many attempts. Try again in about ${Math.ceil(seconds / 60)} min.` :
    'Too many attempts. Wait before trying again.'
}

function PasswordResetForm({ onCancel, onReset }) {
  const [code, setCode] = useState('')
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    if (password !== confirmation) {
      setError('The passwords do not match.')
      return
    }
    setPending(true)
    setError('')
    try {
      const response = await fetch('/api/auth/reset-password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-TalentMatch-Request': '1' },
        body: JSON.stringify({ code: code.trim(), new_password: password }),
      })
      if (response.status === 429) {
        setError(retryMessage(response))
      } else if (response.status === 400 || response.status === 422) {
        setError((await response.json()).detail)
      } else if (response.ok) {
        onReset()
      } else {
        throw new Error('Password reset failed')
      }
    } catch {
      setError('Could not reset the password. Try again.')
    } finally {
      setPassword('')
      setConfirmation('')
      setPending(false)
    }
  }

  return (
    <section aria-labelledby="reset-title" className="sign-in">
      <h2 id="reset-title">Reset recruiter password</h2>
      <p>Ask your TalentMatch operator for a one-time reset code. It expires after 15 minutes.</p>
      <form onSubmit={submit}>
        <fieldset disabled={pending}>
          <div className="documents">
            <label>Reset code
              <input type="password" autoComplete="one-time-code" required
                value={code} onChange={event => setCode(event.target.value)} />
            </label>
            <label>New password
              <input type="password" autoComplete="new-password" required minLength={12} maxLength={128}
                value={password} onChange={event => setPassword(event.target.value)} />
            </label>
            <label>Confirm new password
              <input type="password" autoComplete="new-password" required minLength={12} maxLength={128}
                value={confirmation} onChange={event => setConfirmation(event.target.value)} />
            </label>
          </div>
          <div className="dashboard-controls">
            <button type="submit">{pending ? 'Resetting…' : 'Reset password'}</button>
            <button type="button" onClick={onCancel}>Back to sign-in</button>
          </div>
        </fieldset>
      </form>
      {error && <p role="alert">{error}</p>}
    </section>
  )
}

export default function RecruiterSignIn({ onSignedIn }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [resetOpen, setResetOpen] = useState(false)
  const [resetComplete, setResetComplete] = useState(false)

  async function signIn(event) {
    event.preventDefault()
    setPending(true)
    setError('')
    setResetComplete(false)
    try {
      const response = await fetch('/api/auth/sign-in', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-TalentMatch-Request': '1' },
        body: JSON.stringify({ username: username.trim().toLowerCase(), password }),
      })
      if (response.status === 401) {
        setError('Invalid username or password.')
        return
      }
      if (response.status === 429) {
        setError(retryMessage(response))
        return
      }
      if (!response.ok) throw new Error('Sign-in failed')
      onSignedIn(await response.json())
    } catch {
      setError('Could not sign in. Check your account details and that the API is running.')
    } finally {
      setPassword('')
      setPending(false)
    }
  }

  if (resetOpen) {
    return <PasswordResetForm onCancel={() => setResetOpen(false)} onReset={() => {
      setResetComplete(true)
      setResetOpen(false)
    }} />
  }

  return (
    <section aria-labelledby="sign-in-title" className="sign-in">
      <h2 id="sign-in-title">Recruiter sign-in</h2>
      {resetComplete && <p role="status">Password reset. Sign in with your new password.</p>}
      <form onSubmit={signIn}>
        <fieldset disabled={pending}>
          <div className="documents">
            <label>Username
              <input type="text" autoComplete="username" required maxLength={64}
                value={username} onChange={event => setUsername(event.target.value)} />
            </label>
            <label>Password
              <input type="password" autoComplete="current-password" required maxLength={128}
                value={password} onChange={event => setPassword(event.target.value)} />
            </label>
          </div>
          <div className="dashboard-controls">
            <button type="submit">{pending ? 'Signing in…' : 'Sign in'}</button>
            <button type="button" onClick={() => {
              setError('')
              setPassword('')
              setResetComplete(false)
              setResetOpen(true)
            }}>Forgot password?</button>
          </div>
        </fieldset>
      </form>
      {error && <p role="alert">{error}</p>}
    </section>
  )
}
