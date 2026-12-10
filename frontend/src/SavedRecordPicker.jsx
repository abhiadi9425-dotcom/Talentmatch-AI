import { useState } from 'react'
import { LoadState, useSavedData } from './savedData.jsx'

const pageSize = 10

function RecordChoices({ kind, query, offset, setOffset, onSelect, onUnauthorized }) {
  const params = new URLSearchParams({ q: query, offset, limit: pageSize })
  const { data, error, retry } = useSavedData(`/api/dashboard/${kind}?${params}`, onUnauthorized)
  if (!data) return <LoadState error={error} retry={retry} />
  return (
    <>
      {data.items.length === 0 && <p>No saved {kind} found.</p>}
      {data.items.length > 0 && (
        <ul className="record-choices">
          {data.items.map(record => (
            <li key={record.id}>
              <button type="button" onClick={() => onSelect(record)}>
                {record.full_name ?? record.title} (#{record.id})
              </button>
            </li>
          ))}
        </ul>
      )}
      {(offset > 0 || data.has_more) && (
        <div className="dashboard-controls">
          <button type="button" disabled={!offset} onClick={() => setOffset(offset - pageSize)}>Previous</button>
          <button type="button" disabled={!data.has_more} onClick={() => setOffset(offset + pageSize)}>Next</button>
        </div>
      )}
    </>
  )
}

export default function SavedRecordPicker({ kind, selected, onSelect, onUnauthorized }) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [offset, setOffset] = useState(0)
  const candidate = kind === 'candidates'
  const label = candidate ? 'candidate' : 'job'

  if (selected) {
    return (
      <div className="record-picker">
        <strong>{selected.full_name ?? selected.title} (#{selected.id})</strong>
        <button type="button" onClick={() => onSelect(null)}>Use a new {label}</button>
      </div>
    )
  }

  return (
    <div className="record-picker">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? `Close saved ${kind}` : `Choose saved ${label}`}
      </button>
      {open && (
        <>
          <label className="record-search">
            {candidate ? 'Search saved candidate names' : 'Search saved job titles'}
            <input type="text" value={query} maxLength={200} onKeyDown={event => {
              if (event.key === 'Enter') event.preventDefault()
            }} onChange={event => {
              setQuery(event.target.value)
              setOffset(0)
            }} />
          </label>
          <RecordChoices key={JSON.stringify([query, offset])} kind={kind} query={query} offset={offset}
            setOffset={setOffset} onUnauthorized={onUnauthorized} onSelect={record => {
              onSelect(record)
              setOpen(false)
              setQuery('')
              setOffset(0)
            }} />
        </>
      )}
    </div>
  )
}
