const percentage = new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 1 })

export function formatScore(score) {
  return percentage.format(score)
}

function matchLabel(item) {
  switch (item.match_type) {
    case 'direct': return 'Direct match'
    case 'semantic': return `Semantic match via ${item.resume_evidence}`
    case 'embedding': {
      const cutoff = item.similarity_threshold == null ? '' : ` · cutoff ${item.similarity_threshold.toFixed(2)}`
      return `Embedding match · cosine similarity ${item.similarity.toFixed(2)}${cutoff}`
    }
    default: return 'No qualifying evidence'
  }
}

export default function MatchExplanation({ result, heading = 'h2' }) {
  const Heading = heading
  return (
    <section aria-label="Match result">
      <Heading>{result.score === null ? 'No score available' : `${formatScore(result.score)} skill coverage`}</Heading>
      {result.score === null ? (
        <p>The job description contains no skills recognized by this preview.</p>
      ) : (
        <>
          <p>{result.matched_count} of {result.job_skill_count} recognized job skills have resume evidence.</p>
          {result.contextual_score != null && <p>Contextual baseline {formatScore(result.contextual_score)}</p>}
          <ul className="evidence">
            {result.skills.map(item => (
              <li key={item.skill} className="skill-evidence">
                <strong>{item.skill}</strong>
                <span>{matchLabel(item)}</span>
                <span>Job <q>{item.job_context}</q></span>
                {item.resume_context && <span>Resume <q>{item.resume_context}</q></span>}
                {item.excluded_resume_context && (
                  <span>{item.excluded_reason === 'learning' ? 'Learning only' : 'Negated mention'} <q>{item.excluded_resume_context}</q></span>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
