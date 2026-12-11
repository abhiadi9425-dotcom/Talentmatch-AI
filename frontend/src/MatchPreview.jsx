import { useState } from 'react'
import RecruiterReview from './RecruiterReview.jsx'
import MatchExplanation from './MatchExplanation.jsx'
import SavedRecordPicker from './SavedRecordPicker.jsx'

const lowMemory = import.meta.env.VITE_TALENTMATCH_LOW_MEMORY === '1'

const sample = {
  resume: 'Synthetic resume\nBuilt RESTful endpoints with Python and Postgres. Still learning Docker.',
  job: 'Synthetic backend developer role\nBuild REST APIs with Python, PostgreSQL, and Docker.',
}

export default function MatchPreview({ recruiter, openSignIn, onUnauthorized }) {
  const [resume, setResume] = useState(sample.resume)
  const [jobDraft, setJobDraft] = useState(sample.job)
  const [savedCandidate, setSavedCandidate] = useState(null)
  const [savedJob, setSavedJob] = useState(null)
  const [method, setMethod] = useState('contextual')
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [extracting, setExtracting] = useState(false)
  const [saving, setSaving] = useState(false)
  const [reviewId, setReviewId] = useState(null)
  const [uploadStatus, setUploadStatus] = useState('')
  const job = savedJob?.description ?? jobDraft

  async function uploadPdf(event) {
    const file = event.target.files[0]
    if (!file) return
    event.target.value = ''
    setError('')
    setUploadStatus('')
    if (file.size > 5 * 1024 * 1024) {
      setError('The PDF exceeds the 5 MiB limit.')
      return
    }

    setExtracting(true)
    try {
      const response = await fetch('/api/resumes/extract', {
        method: 'POST',
        headers: { 'Content-Type': 'application/pdf' },
        body: file,
      })
      const payload = await response.json()
      if (!response.ok) {
        setError(typeof payload.detail === 'string' ? payload.detail : 'Could not extract text from the PDF.')
        return
      }
      setResume(payload.text)
      setResult(null)
      const ocrPages = payload.ocr_page_count
      const ocr = ocrPages > 0 ? ` OCR read ${ocrPages} ${ocrPages === 1 ? 'page' : 'pages'}.` : ''
      const unreadable = payload.unreadable_pages.length > 0 ? ` Unreadable pages: ${payload.unreadable_pages.join(', ')}.` : ''
      const pages = payload.page_count === 1 ? '1 page' : `${payload.page_count} pages`
      setUploadStatus(`Processed ${pages}.${ocr}${unreadable} Review the text before comparing.`)
    } catch {
      setError('Could not extract text from the PDF. Check that the API is running and try again.')
    } finally {
      setExtracting(false)
    }
  }

  async function submit(event) {
    event.preventDefault()
    setPending(true)
    setError('')
    setResult(null)
    try {
      const response = await fetch('/api/matches/preview', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ resume_text: resume, job_description: job, method }),
      })
      const preview = await response.json()
      if (!response.ok) {
        setError(typeof preview.detail === 'string' ? preview.detail : 'Could not compare the documents.')
        return
      }
      setReviewId(crypto.randomUUID())
      setResult(preview)
    } catch {
      setError('Could not compare the documents. Check that the API is running and try again.')
    } finally {
      setPending(false)
    }
  }

  return (
    <>
      <h2>Compare a resume and job description</h2>
      <p>Use a synthetic resume PDF or paste synthetic text. Review the skill mentions and gaps before drawing conclusions.</p>
      <form onSubmit={submit}>
        <fieldset disabled={pending || extracting || saving}>
          {recruiter && (
            <div className="documents record-pickers">
              <SavedRecordPicker kind="candidates" selected={savedCandidate} onUnauthorized={onUnauthorized}
                onSelect={record => {
                  setSavedCandidate(record)
                  setResult(null)
                }} />
              <SavedRecordPicker kind="jobs" selected={savedJob} onUnauthorized={onUnauthorized}
                onSelect={record => {
                  setSavedJob(record)
                  setResult(null)
                }} />
            </div>
          )}
          <label className="pdf-upload">
            Upload a synthetic resume PDF
            <input type="file" accept=".pdf,application/pdf" aria-describedby="pdf-limits" onChange={uploadPdf} />
          </label>
          <p id="pdf-limits">
            Up to 5 MiB and 10 pages. {lowMemory
              ? 'Upload a PDF with selectable text or paste the resume text.'
              : 'Scanned pages are read with OCR.'}
          </p>
          <p role="status">{extracting ? 'Extracting PDF text…' : uploadStatus}</p>
          <div className="documents">
            <label>
              Synthetic resume
              <textarea value={resume} required maxLength={20000} onChange={event => {
                setResume(event.target.value)
                setResult(null)
              }} />
            </label>
            <label>
              {savedJob ? 'Saved job description' : 'Synthetic job description'}
              <textarea value={job} readOnly={Boolean(savedJob)} required maxLength={20000} onChange={event => {
                setJobDraft(event.target.value)
                setResult(null)
              }} />
            </label>
          </div>
          <label className="matching-method">
            Matching method
            <select value={method} onChange={event => {
              setMethod(event.target.value)
              setResult(null)
            }}>
              <option value="contextual">Contextual</option>
              {!lowMemory && (
                <option value="embedding">Embedding-assisted</option>
              )}
            </select>
          </label>
          <button disabled={!resume.trim() || !job.trim()}>
            {pending ? 'Comparing…' : 'Compare documents'}
          </button>
        </fieldset>
      </form>
      {error && <p role="alert">{error}</p>}
      <div aria-live="polite">{result && <MatchExplanation result={result} />}</div>
      {result?.score != null && (
        recruiter ? (
          <RecruiterReview key={reviewId} reviewId={reviewId} preview={result} resume={resume} job={job}
            savedCandidate={savedCandidate} savedJob={savedJob} saving={saving} setSaving={setSaving}
            method={method} onUnauthorized={onUnauthorized} />
        ) : (
          <p><button type="button" onClick={openSignIn}>Sign in to save a review</button></p>
        )
      )}
    </>
  )
}
