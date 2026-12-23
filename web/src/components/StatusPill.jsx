/* Status is always printed as a word. The fill repeats it, never replaces it. */
export default function StatusPill({ status, count, variant = 'row' }) {
  const key = status === 'Confirmed' ? 'confirmed' : status === 'Unclear' ? 'unclear' : 'missing'

  if (variant === 'summary') {
    return (
      <span className={`status-tag status-tag-summary tag-${key}`}>
        <span className="status-word">{status}</span>
        {count === undefined ? null : <span className="status-count">{count}</span>}
      </span>
    )
  }

  return <span className={`status-tag tag-row tag-${key}`}>{status}</span>
}
