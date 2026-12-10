import { useEffect, useState } from 'react'

export function useSavedData(path, onUnauthorized) {
  const [state, setState] = useState({ data: null, error: '' })
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      try {
        const response = await fetch(path, { signal: controller.signal })
        if (response.status === 401) {
          if (!controller.signal.aborted) onUnauthorized()
          return
        }
        if (!response.ok) throw new Error('Request failed')
        const data = await response.json()
        if (!controller.signal.aborted) setState({ data, error: '' })
      } catch {
        if (!controller.signal.aborted) {
          setState({ data: null, error: 'Could not load saved data. Check that the API and PostgreSQL are running.' })
        }
      }
    }
    load()
    return () => controller.abort()
  }, [path, attempt, onUnauthorized])

  return {
    ...state,
    retry: () => {
      setState({ data: null, error: '' })
      setAttempt(value => value + 1)
    },
  }
}

export function LoadState({ error, retry }) {
  if (!error) return <p role="status">Loading saved data…</p>
  return (
    <div>
      <p role="alert">{error}</p>
      <button type="button" onClick={retry}>Retry</button>
    </div>
  )
}
