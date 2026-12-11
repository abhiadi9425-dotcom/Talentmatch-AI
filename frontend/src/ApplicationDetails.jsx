import { useState } from 'react'
import { LoadState, useSavedData } from './savedData.jsx'

export const stages = {
  applied: 'Applied', screening: 'Screening', interview: 'Interview',
  offer: 'Offer', hired: 'Hired', rejected: 'Rejected',
}

const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export default function ApplicationDetails({ id, onBack, onUnauthorized, onStageChange }) {
  const path = `/api/dashboard/applications/${id}`
  const { data, error, retry } = useSavedData(path, onUnauthorized)
  const [updated, setUpdated] = useState(null)
  const [selection, setSelection] = useState(null)
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)
  const [feedback, setFeedback] = useState(null)
  const application = updated ?? data
  const stage = selection ?? application?.stage

  async function save(event) {
    event.preventDefault()
    setSaving(true)
    setFeedback(null)
    try {
      const response = await fetch(`${path}/stage`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json', 'X-TalentMatch-Request': '1' },
        body: JSON.stringify({ stage, expected_revision: application.revision, note }),
      })
      if (response.status === 401) {
        onUnauthorized()
      } else if (response.status === 409) {
        setFeedback({ error: 'Another recruiter changed this stage. Reload the application before saving.', conflict: true })
      } else if (response.ok) {
        setUpdated(await response.json())
        setSelection(null)
        setNote('')
        setFeedback({ success: 'Application stage updated.' })
        onStageChange()
      } else {
        throw new Error('Could not update application')
      }
    } catch {
      setFeedback({ error: 'Could not update the application stage. Try again.' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <button type="button" onClick={onBack}>Back to applications</button>
      {!application ? <LoadState error={error} retry={retry} /> : (
        <article className="saved-record application-detail">
          <h3>{application.candidate_name} <span className="record-role">· {application.job_title}</span></h3>
          <p>Current stage <strong>{stages[application.stage]}</strong></p>
          <form onSubmit={save}>
            <label>
              Hiring stage{' '}
              <select value={stage} disabled={saving || feedback?.conflict}
                onChange={event => setSelection(event.target.value)}>
                {Object.entries(stages).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <label className="application-stage-note">
              Stage change note (optional)
              <textarea rows={3} maxLength={2000} value={note}
                disabled={saving || feedback?.conflict} onChange={event => setNote(event.target.value)} />
            </label>
            <div><button type="submit" disabled={saving || feedback?.conflict || stage === application.stage}>
              {saving ? 'Saving…' : 'Save stage'}
            </button></div>
          </form>
          {feedback?.error && <p role="alert">{feedback.error}</p>}
          {feedback?.success && <p role="status">{feedback.success}</p>}
          {feedback?.conflict && <button type="button" onClick={() => {
            setUpdated(null)
            setSelection(null)
            setFeedback(null)
            retry()
          }}>Reload application</button>}
          <h4>Stage history</h4>
          <ol className="application-history">
            {application.history.map(event => (
              <li key={event.revision}>
                <strong>{stages[event.stage]}</strong>{' · '}
                <time dateTime={event.changed_at}>{dateTime.format(new Date(event.changed_at))}</time>
                {event.recruiter && ` · ${event.recruiter}`}
                {event.note && <p className="saved-text application-history-note">{event.note}</p>}
              </li>
            ))}
          </ol>
          {application.revision > application.history.length && <p>Showing the latest 100 changes.</p>}
        </article>
      )}
    </div>
  )
}
