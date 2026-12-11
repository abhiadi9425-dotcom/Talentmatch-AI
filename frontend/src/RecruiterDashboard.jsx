import { useRef, useState } from 'react'
import MatchExplanation, { formatScore } from './MatchExplanation.jsx'
import { LoadState, useSavedData } from './savedData.jsx'
import ApplicationDetails, { stages } from './ApplicationDetails.jsx'

const views = { reviews: 'Reviewed matches', candidates: 'Candidates', jobs: 'Jobs', applications: 'Applications' }
const pageSize = 10
const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

function SavedReview({ id, onUnauthorized, showApplication }) {
  const { data, error, retry } = useSavedData(`/api/dashboard/reviews/${id}`, onUnauthorized)
  const [tracking, setTracking] = useState(false)
  const [trackingError, setTrackingError] = useState('')

  async function track() {
    setTracking(true)
    setTrackingError('')
    try {
      const response = await fetch(`/api/dashboard/applications/from-review/${id}`, {
        method: 'POST',
        headers: { 'X-TalentMatch-Request': '1' },
      })
      if (response.status === 401) {
        onUnauthorized()
      } else if (response.ok) {
        showApplication((await response.json()).id)
      } else {
        throw new Error('Could not track application')
      }
    } catch {
      setTrackingError('Could not open application tracking. Try again.')
    } finally {
      setTracking(false)
    }
  }

  if (!data) return <LoadState error={error} retry={retry} />
  return (
    <div className="saved-review">
      <h4>Review note</h4>
      <p className="saved-text">{data.review_note || 'No note recorded.'}</p>
      <p>Scoring version <code>{data.scoring_version}</code></p>
      <MatchExplanation result={data.explanation} heading="h4" />
      <button type="button" disabled={tracking} onClick={track}>
        {tracking ? 'Opening…' : 'Track application'}
      </button>
      {trackingError && <p role="alert">{trackingError}</p>}
    </div>
  )
}

function RecordsPage({ view, offset, filter, stage, search, changePage, showReviews, showApplication, trackApplication, onUnauthorized }) {
  const params = new URLSearchParams({ limit: pageSize, offset })
  if (filter) params.set(filter.field, filter.id)
  if (view === 'applications') {
    if (stage) params.set('stage', stage)
    if (search) params.set('q', search)
  }
  const { data, error, retry } = useSavedData(`/api/dashboard/${view}?${params}`, onUnauthorized)
  const [openReview, setOpenReview] = useState(null)

  if (!data) return <LoadState error={error} retry={retry} />
  return (
    <>
      {data.items.length === 0 && (
        <p>{search ? 'No applications match your search.' : `No saved ${views[view].toLowerCase()} found.`}</p>
      )}
      <ul className="saved-records">
        {data.items.map(item => (
          <li key={item.review_id ?? item.id} className="saved-record">
            {view === 'reviews' ? (
              <>
                <h3>{item.candidate_name} <span className="record-role">· {item.job_title}</span></h3>
                <p><strong>{formatScore(item.score)}</strong>{' · '}
                  <time dateTime={item.created_at}>{dateTime.format(new Date(item.created_at))}</time>
                </p>
                <button type="button" aria-expanded={openReview === item.review_id} onClick={() => {
                  setOpenReview(openReview === item.review_id ? null : item.review_id)
                }}>{openReview === item.review_id ? 'Hide review' : 'View review'}</button>
                {openReview === item.review_id && <SavedReview key={item.review_id} id={item.review_id}
                  onUnauthorized={onUnauthorized} showApplication={trackApplication} />}
              </>
            ) : view === 'applications' ? (
              <>
                <h3>{item.candidate_name} <span className="record-role">· {item.job_title}</span></h3>
                <p><strong>{stages[item.stage]}</strong>{' · '}
                  <time dateTime={item.updated_at}>{dateTime.format(new Date(item.updated_at))}</time>
                </p>
                <button type="button" onClick={() => showApplication(item.id)}>View application</button>
              </>
            ) : (
              <>
                <h3>{item.full_name ?? item.title}</h3>
                <p>Record #{item.id}{' · '}
                  <time dateTime={item.created_at}>{dateTime.format(new Date(item.created_at))}</time>
                </p>
                {view === 'jobs' && (
                  <details><summary>Job description</summary><p className="saved-text">{item.description}</p></details>
                )}
                <button type="button" onClick={() => showReviews({
                  field: view === 'jobs' ? 'job_id' : 'candidate_id',
                  id: item.id,
                  label: item.full_name ?? item.title,
                })}>View related reviews</button>
              </>
            )}
          </li>
        ))}
      </ul>
      {(offset > 0 || data.has_more) && (
        <nav aria-label="Saved record pages" className="dashboard-controls">
          <button type="button" disabled={!offset} onClick={() => changePage(offset - pageSize)}>Previous</button>
          <span>Page {offset / pageSize + 1}</span>
          <button type="button" disabled={!data.has_more} onClick={() => changePage(offset + pageSize)}>Next</button>
        </nav>
      )}
    </>
  )
}

export default function RecruiterDashboard({ onUnauthorized }) {
  const [view, setView] = useState('reviews')
  const [offset, setOffset] = useState(0)
  const [filter, setFilter] = useState(null)
  const [applicationId, setApplicationId] = useState(null)
  const [stage, setStage] = useState('')
  const [search, setSearch] = useState('')
  const heading = useRef(null)
  const stageCounts = useSavedData('/api/dashboard/applications/stage-counts', onUnauthorized)

  function changeView(next, nextFilter = null) {
    setView(next)
    setOffset(0)
    setFilter(nextFilter)
    setApplicationId(null)
    setStage('')
    setSearch('')
    heading.current?.focus()
  }

  function trackApplication(id) {
    stageCounts.retry()
    showApplication(id)
  }

  function showApplication(id) {
    setView('applications')
    setFilter(null)
    setApplicationId(id)
    heading.current?.focus()
  }

  return (
    <section aria-labelledby="dashboard-title" className="dashboard">
      <h2 id="dashboard-title" tabIndex={-1} ref={heading}>Recruiter dashboard</h2>
      <section aria-labelledby="pipeline-title">
        <h3 id="pipeline-title">Hiring pipeline</h3>
        {stageCounts.data ? (
          <dl className="pipeline-counts">
            {Object.entries(stages).map(([stage, label]) => (
              <div key={stage}>
                <dt>{label}</dt>
                <dd>{stageCounts.data[stage]}</dd>
              </div>
            ))}
          </dl>
        ) : <LoadState error={stageCounts.error} retry={stageCounts.retry} />}
      </section>
      <nav aria-label="Saved records" className="dashboard-controls">
        {Object.entries(views).map(([key, label]) => (
          <button key={key} type="button" aria-pressed={view === key} onClick={() => changeView(key)}>{label}</button>
        ))}
      </nav>
      {filter && <p>Reviewed matches for <strong>{filter.label}</strong>{' '}
        <button type="button" onClick={() => changeView('reviews')}>Clear filter</button>
      </p>}
      {applicationId != null ? (
        <ApplicationDetails key={applicationId} id={applicationId} onUnauthorized={onUnauthorized} onStageChange={stageCounts.retry}
          onBack={() => {
            setApplicationId(null)
            heading.current?.focus()
          }} />
      ) : (
        <>
          {view === 'applications' && (
            <form className="application-filter" onSubmit={event => {
              event.preventDefault()
              setSearch(new FormData(event.currentTarget).get('q').trim())
              setOffset(0)
            }}>
              <label>
                Search by candidate name or job title
                <input type="search" name="q" maxLength={200} defaultValue={search} />
              </label>
              <button type="submit">Search applications</button>
              <label>
                Filter by hiring stage
                <select value={stage} onChange={event => {
                  setStage(event.target.value)
                  setOffset(0)
                }}>
                  <option value="">All stages</option>
                  {Object.entries(stages).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </select>
              </label>
            </form>
          )}
          <RecordsPage key={`${view}:${offset}:${filter?.field}:${filter?.id}:${stage}:${search}`} view={view} offset={offset}
            filter={filter} stage={stage} search={search} changePage={setOffset} onUnauthorized={onUnauthorized}
            showReviews={value => changeView('reviews', value)} showApplication={showApplication}
            trackApplication={trackApplication} />
        </>
      )}
    </section>
  )
}
