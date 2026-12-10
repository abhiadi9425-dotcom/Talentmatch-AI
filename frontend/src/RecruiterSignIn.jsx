import { useState } from 'react'

export default function RecruiterSignIn({ onSignedIn }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  async function signIn(event) {
    event.preventDefault()
    setPending(true)
    setError('')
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
      if (!response.ok) throw new Error('Sign-in failed')
      onSignedIn(await response.json())
    } catch {
      setError('Could not sign in. Check your account details and that the API is running.')
    } finally {
      setPassword('')
      setPending(false)
    }
  }

  return (
    <section aria-labelledby="sign-in-title" className="sign-in">
      <h2 id="sign-in-title">Recruiter sign-in</h2>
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
          <button type="submit">{pending ? 'Signing in…' : 'Sign in'}</button>
        </fieldset>
      </form>
      {error && <p role="alert">{error}</p>}
    </section>
  )
}
