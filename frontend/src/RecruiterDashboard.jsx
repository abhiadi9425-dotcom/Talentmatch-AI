import { useRef, useState } from 'react'
import MatchExplanation, { formatScore } from './MatchExplanation.jsx'
import { LoadState, useSavedData } from './savedData.jsx'

const views = { reviews: 'Reviewed matches', candidates: 'Candidates', jobs: 'Jobs' }
const pageSize = 10
const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

function SavedReview({ id, onUnauthorized }) {
  const { data, error, retry } = useSavedData(`/api/dashboard/reviews/${id}`, onUnauthorized)
  if (!data) return <LoadState error={error} retry={retry} />
  return (
    <div className="saved-review">
      <h4>Review note</h4>
      <p className="saved-text">{data.review_note || 'No note recorded.'}</p>
      <p>Scoring version <code>{data.scoring_version}</code></p>
      <MatchExplanation result={data.explanation} heading="h4" />
    </div>
  )
}

function RecordsPage({ view, offset, filter, changePage, showReviews, onUnauthorized }) {
  const params = new URLSearchParams({ limit: pageSize, offset })
  if (filter) params.set(filter.field, filter.id)
  const { data, error, retry } = useSavedData(`/api/dashboard/${view}?${params}`, onUnauthorized)
  const [openReview, setOpenReview] = useState(null)

  if (!data) return <LoadState error={error} retry={retry} />
  return (
    <>
      {data.items.length === 0 && <p>No saved {views[view].toLowerCase()} found.</p>}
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
                {openReview === item.review_id && <SavedReview key={item.review_id} id={item.review_id} onUnauthorized={onUnauthorized} />}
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
  const heading = useRef(null)

  function changeView(next, nextFilter = null) {
    setView(next)
    setOffset(0)
    setFilter(nextFilter)
    heading.current?.focus()
  }

  return (
    <section aria-labelledby="dashboard-title" className="dashboard">
      <h2 id="dashboard-title" tabIndex={-1} ref={heading}>Recruiter dashboard</h2>
      <nav aria-label="Saved records" className="dashboard-controls">
        {Object.entries(views).map(([key, label]) => (
          <button key={key} type="button" aria-pressed={view === key} onClick={() => changeView(key)}>{label}</button>
        ))}
      </nav>
      {filter && <p>Reviewed matches for <strong>{filter.label}</strong>{' '}
        <button type="button" onClick={() => changeView('reviews')}>Clear filter</button>
      </p>}
      <RecordsPage key={`${view}:${offset}:${filter?.field}:${filter?.id}`} view={view} offset={offset}
        filter={filter} changePage={setOffset} onUnauthorized={onUnauthorized}
        showReviews={value => changeView('reviews', value)} />
    </section>
  )
}
