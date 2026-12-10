import { useState } from 'react'

export default function RecruiterReview({
  reviewId, preview, resume, job, savedCandidate, savedJob, saving, setSaving, method, onUnauthorized,
}) {
  const [candidateName, setCandidateName] = useState('')
  const [jobTitle, setJobTitle] = useState('')
  const [note, setNote] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const [receipt, setReceipt] = useState(null)
  const [error, setError] = useState('')

  async function save(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      const response = await fetch('/api/reviews', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-TalentMatch-Request': '1' },
        body: JSON.stringify({
          review_id: reviewId,
          resume_text: resume,
          job_description: job,
          method,
          ...(savedCandidate ? { candidate_id: savedCandidate.id } : { candidate_name: candidateName }),
          ...(savedJob ? { job_id: savedJob.id } : { job_title: jobTitle }),
          review_note: note,
          confirmed,
          preview,
        }),
      })
      if (response.status === 401) {
        onUnauthorized()
        return
      }
      const payload = await response.json()
      if (!response.ok) {
        setError(typeof payload.detail === 'string' ? payload.detail : 'Check the review fields and try again.')
        return
      }
      setReceipt(payload)
    } catch {
      setError('Could not confirm the save. Retry with the same review details.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="review" aria-labelledby="review-title">
      <h2 id="review-title">Recruiter review</h2>
      {receipt ? (
        <p role="status">
          Saved review for {receipt.candidate_name} and {receipt.job_title}.
          {' '}Candidate #{receipt.candidate_id}, job #{receipt.job_id}.
        </p>
      ) : (
        <form onSubmit={save}>
          <fieldset disabled={saving}>
            <div className="documents">
              {savedCandidate ? <p>Candidate <strong>{savedCandidate.full_name}</strong></p> : <label>
                Synthetic candidate name
                <input required maxLength={200} value={candidateName} onChange={event => setCandidateName(event.target.value)} />
              </label>}
              {savedJob ? <p>Job <strong>{savedJob.title}</strong></p> : <label>
                Job title
                <input required maxLength={200} value={jobTitle} onChange={event => setJobTitle(event.target.value)} />
              </label>}
            </div>
            <label className="review-note">
              Review note (optional)
              <textarea maxLength={2000} value={note} onChange={event => setNote(event.target.value)} />
            </label>
            <label>
              <input type="checkbox" required checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />
              {' '}I reviewed the score and source evidence above.
            </label>
            <div>
              <button disabled={!confirmed || (!savedCandidate && !candidateName.trim()) || (!savedJob && !jobTitle.trim())}>
                {saving ? 'Saving…' : 'Save reviewed match'}
              </button>
            </div>
          </fieldset>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  )
}
