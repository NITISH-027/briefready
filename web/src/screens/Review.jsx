import { useEffect, useMemo, useRef, useState } from 'react'
import StatusPill from '../components/StatusPill.jsx'
import CopyButton from '../components/CopyButton.jsx'
import { sectionTitle } from '../lib/brief.js'

const BEAT_MS = 600

function prefersReducedMotion() {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  )
}

/* The one motion in the product: on arrival, the numeral counts from the full
   checklist down to what the request settled, and the meter fills in checklist
   order, both over the same 600ms beat. Reduced motion draws the final state at
   once, with no transition at all. */
function useSettledBeat(settled, total) {
  const reduced = prefersReducedMotion()
  const [shown, setShown] = useState(reduced ? settled : total)
  const [lit, setLit] = useState(reduced)

  useEffect(() => {
    if (prefersReducedMotion()) {
      setShown(settled)
      setLit(true)
      return undefined
    }

    let frame = 0
    const start = performance.now()
    const step = (now) => {
      const progress = Math.min(1, (now - start) / BEAT_MS)
      const eased = 1 - Math.pow(1 - progress, 3)
      setShown(Math.round(total + (settled - total) * eased))
      if (progress < 1) frame = requestAnimationFrame(step)
      else setShown(settled)
    }
    frame = requestAnimationFrame(step)
    const timer = setTimeout(() => setLit(true), 16)

    return () => {
      cancelAnimationFrame(frame)
      clearTimeout(timer)
    }
  }, [settled, total])

  return [shown, lit]
}

function highlightSegments(source, rows) {
  const spans = rows
    .filter((row) => row.span_start !== null && row.span_end !== null)
    .map((row) => ({ start: row.span_start, end: row.span_end, status: row.status, id: row.id }))
    .sort((a, b) => a.start - b.start)

  const segments = []
  let cursor = 0
  for (const span of spans) {
    if (span.start < cursor) continue
    if (span.start > cursor) segments.push({ text: source.slice(cursor, span.start) })
    segments.push({ text: source.slice(span.start, span.end), status: span.status, id: span.id })
    cursor = span.end
  }
  if (cursor < source.length) segments.push({ text: source.slice(cursor) })
  return segments
}

export default function Review({ run, sourceText, onBack, onNext, onRetry, busy, elapsed }) {
  const { rows, counts } = run
  const segments = useMemo(() => highlightSegments(sourceText, rows), [sourceText, rows])
  const [settledShown, lit] = useSettledBeat(counts.settled, counts.total)
  const [statusFilter, setStatusFilter] = useState('All')
  const [pulsed, setPulsed] = useState(null)
  const pulseTimerRef = useRef(null)

  useEffect(() => {
    return () => {
      if (pulseTimerRef.current) clearTimeout(pulseTimerRef.current)
    }
  }, [])

  function triggerPulse(type, id) {
    if (pulseTimerRef.current) clearTimeout(pulseTimerRef.current)
    setPulsed(null)
    requestAnimationFrame(() => {
      setPulsed({ type, id })
      pulseTimerRef.current = setTimeout(() => setPulsed(null), 600)
    })
  }

  function handleMarkClick(id, status) {
    const scrollToRow = () => {
      const el = document.getElementById(`row-${id}`)
      if (el) {
        el.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth', block: 'center' })
        triggerPulse('row', id)
      }
    }
    if (statusFilter !== 'All' && statusFilter !== status) {
      setStatusFilter('All')
      requestAnimationFrame(scrollToRow)
    } else {
      scrollToRow()
    }
  }

  function handleRowClick(event, id) {
    if (event.target.closest('button')) return
    const el = document.getElementById(`mark-${id}`)
    if (el) {
      el.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth', block: 'center' })
      triggerPulse('mark', id)
    }
  }

  const visibleRows = useMemo(
    () => (statusFilter === 'All' ? rows : rows.filter((row) => row.status === statusFilter)),
    [rows, statusFilter],
  )

  const groups = useMemo(() => {
    const order = []
    const bySection = new Map()
    for (const row of visibleRows) {
      if (!bySection.has(row.section)) {
        bySection.set(row.section, [])
        order.push(row.section)
      }
      bySection.get(row.section).push(row)
    }
    return order.map((id) => ({ id, rows: bySection.get(id) }))
  }, [visibleRows])

  const filterOptions = [
    { key: 'All', label: `All ${counts.total}` },
    { key: 'Confirmed', label: `Confirmed ${counts.confirmed}` },
    { key: 'Unclear', label: `Unclear ${counts.unclear}` },
    { key: 'Missing', label: `Missing ${counts.missing}` },
  ]

  const sections = run.checklist?.sections || []
  const runLabel = run.recorded
    ? 'Recorded response, no model call'
    : `${run.model} · ${(run.latency_ms / 1000).toFixed(1)}s · ${run.attempts} attempt${run.attempts === 1 ? '' : 's'}`

  return (
    <main className="screen screen-review">
      <h1 className="visually-hidden">Review: the checklist run against the client's words</h1>

      <section className="review-strip counts" aria-label="How many decisions the request settled">
        <p className="strip-count">
          <strong className="strip-num">{settledShown}</strong>
          <span className="strip-text">
            of {counts.total} decisions settled by the request
          </span>
        </p>
        <ul className="strip-tags">
          <li>
            <StatusPill status="Confirmed" count={counts.confirmed} variant="summary" />
          </li>
          <li>
            <StatusPill status="Unclear" count={counts.unclear} variant="summary" />
          </li>
          <li>
            <StatusPill status="Missing" count={counts.missing} variant="summary" />
          </li>
        </ul>
      </section>

      <ol className="meter" aria-hidden="true">
        {rows.map((row, index) => (
          <li
            key={row.id}
            className={`meter-seg is-${row.status.toLowerCase()}${lit ? ' is-lit' : ''}`}
            style={{ '--seg': index }}
          />
        ))}
      </ol>
      <p className="review-meta">{runLabel}</p>

      {run.suspect ? (
        <div className="note note-error" role="alert">
          <strong>This run looks wrong.</strong>
          <p>
            All {counts.total} decisions came back Missing, which means the model call failed or returned
            nothing usable. This is not an answer about the request, and nothing here should be sent to the
            client.
          </p>
          <button type="button" className="btn btn-primary" onClick={onRetry} disabled={busy}>
            {busy ? `Retrying… ${elapsed}s` : 'Run it again'}
          </button>
        </div>
      ) : null}

      {run.discarded?.length ? (
        <p className="discard-note">
          {run.discarded.length} quote{run.discarded.length === 1 ? '' : 's'} the model returned could not be
          found in the pasted text, so {run.discarded.length === 1 ? 'that line fell' : 'those lines fell'} to
          Missing. A quote that is not in the client's words is not evidence.
        </p>
      ) : null}

      <div className="review-grid">
        <section className="client-pane" aria-labelledby="client-heading">
          <h2 id="client-heading" className="pane-title">
            The client's words
          </h2>
          <div className="client-text">
            {segments.map((segment, index) =>
              segment.status ? (
                <mark
                  key={index}
                  id={`mark-${segment.id}`}
                  className={`hl hl-${segment.status.toLowerCase()}${
                    pulsed?.type === 'mark' && pulsed.id === segment.id ? ' is-pulsed' : ''
                  }`}
                  title={`${segment.id} · ${segment.status}`}
                  onClick={() => handleMarkClick(segment.id, segment.status)}
                >
                  {segment.text}
                </mark>
              ) : (
                <span key={index}>{segment.text}</span>
              ),
            )}
          </div>
          <p className="pane-foot">
            Highlighted spans are the only evidence in the product. A line without one cannot be Confirmed.
          </p>
        </section>

        <section className="checklist-pane" aria-labelledby="checklist-heading">
          <div className="checklist-head">
            <h2 id="checklist-heading" className="pane-title">
              The checklist
            </h2>
            <div className="status-filters" role="group" aria-label="Filter checklist by status">
              {filterOptions.map((option) => (
                <button
                  key={option.key}
                  type="button"
                  className={`filter-btn${statusFilter === option.key ? ' is-active' : ''}`}
                  aria-pressed={statusFilter === option.key}
                  onClick={() => setStatusFilter(option.key)}
                >
                  {option.label}
                </button>
              ))}
            </div>
          </div>
          {groups.map((group) => (
            <section key={group.id} className="checklist-group" aria-labelledby={`section-${group.id}`}>
              <h3 id={`section-${group.id}`} className="group-title">
                {sectionTitle(sections, group.id)}
              </h3>
              <ol className="rows">
                {group.rows.map((row) => (
                  <li
                    key={row.id}
                    id={`row-${row.id}`}
                    className={`row is-${row.status.toLowerCase()}${
                      pulsed?.type === 'row' && pulsed.id === row.id ? ' is-pulsed' : ''
                    }`}
                    tabIndex={0}
                    aria-labelledby={`decision-${row.id}`}
                    onClick={(event) => handleRowClick(event, row.id)}
                  >
                    <span
                      className={`row-edge edge-${row.status.toLowerCase()}`}
                      aria-hidden="true"
                    />
                    <span className="row-id">{row.id}</span>
                    <div className="row-body">
                      <p id={`decision-${row.id}`} className="row-decision">
                        {row.decision}
                      </p>
                      {row.span ? (
                        <p className="row-span">"{row.span}"</p>
                      ) : (
                        <p className="row-span row-span-empty">No words in the request.</p>
                      )}
                      {row.status !== 'Confirmed' ? (
                        <div className="row-unsettled">
                          <p>
                            <span className="mini-label">
                              {row.status === 'Unclear' ? 'Define' : 'Default'}
                            </span>
                            {row.default}
                          </p>
                          <p>
                            <span className="mini-label">Ask</span>
                            {row.question}
                          </p>
                          <CopyButton text={row.question} label="Copy question" className="btn btn-tiny" />
                        </div>
                      ) : null}
                    </div>
                    <div className="row-status">
                      <StatusPill status={row.status} />
                    </div>
                  </li>
                ))}
              </ol>
            </section>
          ))}
        </section>
      </div>

      <div className="actions">
        <button type="button" className="btn btn-primary" onClick={onNext}>
          Build the brief
        </button>
        <span className="actions-hint">
          {counts.unsettled} of {counts.total} lines will print To be confirmed.
        </span>
        <button type="button" className="btn btn-quiet" onClick={onBack}>
          Back to the paste
        </button>
      </div>
    </main>
  )
}
