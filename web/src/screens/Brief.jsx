import { useMemo } from 'react'
import CopyButton from '../components/CopyButton.jsx'
import {
  TBC,
  briefText,
  bothListsText,
  buildDeliverables,
  lineState,
  sectionTitle,
  splitQuestions,
} from '../lib/brief.js'

function BriefRow({ row, edit, authorName, onEdit, onReset }) {
  const state = lineState(row, edit)
  const value = edit?.assumed ? edit.value : row.span
  const who = authorName.trim() || 'you'

  return (
    <li className={`brief-row is-${state}`}>
      <span className="brief-label">{row.decision}</span>

      {state === 'open' ? (
        <span className="brief-tbc">{TBC}</span>
      ) : (
        <span className="brief-line">
          <span className={`brief-dot ${state === 'assumed' ? 'dot-assumed' : ''}`} aria-hidden="true" />
          <label className="visually-hidden" htmlFor={`line-${row.id}`}>
            {row.decision}
          </label>
          <input
            id={`line-${row.id}`}
            className="brief-input"
            value={value}
            onChange={(event) => onEdit(row.id, event.target.value)}
          />
          <span className="brief-edit" aria-hidden="true">
            Edit
          </span>
        </span>
      )}

      {state === 'assumed' ? (
        <span className="brief-tag tag-assumed">
          Assumed by {who}
          <button type="button" className="link-button" onClick={() => onReset(row.id)}>
            reset
          </button>
        </span>
      ) : null}

      {state === 'confirmed' ? (
        <span className="brief-tag">The client's words</span>
      ) : null}

      {state === 'open' && row.question ? <span className="brief-ask">Ask: {row.question}</span> : null}
    </li>
  )
}

export default function Brief({ run, edits, onEdit, onReset, authorName, onAuthorChange, onBack, onNext }) {
  const sections = run.checklist?.sections || []
  const groups = useMemo(() => {
    const order = []
    const bySection = new Map()
    for (const row of run.rows) {
      if (!bySection.has(row.section)) {
        bySection.set(row.section, [])
        order.push(row.section)
      }
      bySection.get(row.section).push(row)
    }
    return order.map((id) => ({ id, rows: bySection.get(id) }))
  }, [run.rows])

  const deliverables = buildDeliverables(run, edits)
  const text = briefText({ run, edits, authorName })
  const { clarify, decide } = splitQuestions(run)
  const questionText = bothListsText(clarify, decide)
  const confirmed = run.rows.filter((row) => lineState(row, edits[row.id]) === 'confirmed').length
  const assumed = run.rows.filter((row) => lineState(row, edits[row.id]) === 'assumed').length
  const missing = run.rows.filter((row) => row.status === 'Missing').length
  const unclear = run.rows.filter((row) => row.status === 'Unclear').length
  const label = run.checklist?.label || 'Website'

  return (
    <main className="screen screen-brief">
      <h1 className="visually-hidden">Brief: the clean document, built from Confirmed lines</h1>

      <div className="brief-layout">
        <aside className="rail" aria-label="What the brief carries">
          <div className="rail-count">
            <span className="rail-bar bar-confirmed" aria-hidden="true" />
            <span className="rail-num">{confirmed}</span>
            <span className="rail-label">Confirmed</span>
          </div>
          <div className="rail-count">
            <span className="rail-bar bar-unclear" aria-hidden="true" />
            <span className="rail-num">{unclear}</span>
            <span className="rail-label">Unclear</span>
          </div>
          <div className="rail-count">
            <span className="rail-bar bar-missing" aria-hidden="true" />
            <span className="rail-num">{missing}</span>
            <span className="rail-label">Missing</span>
          </div>

          <div className="rail-actions">
            <CopyButton
              text={text}
              label="Copy brief"
              className="btn btn-primary"
              copiedLabel="Brief copied"
            />
            <CopyButton
              text={questionText}
              label="Copy questions"
              className="btn btn-quiet"
              copiedLabel="Questions copied"
            />
            <button type="button" className="btn btn-quiet" onClick={onBack}>
              Back to the review
            </button>
          </div>

          <div className="author-field">
            <label htmlFor="author-name">Your name, for anything you change</label>
            <input
              id="author-name"
              value={authorName}
              onChange={(event) => onAuthorChange(event.target.value)}
              placeholder="e.g. Nitish"
              autoComplete="off"
            />
          </div>
        </aside>

        <article className="brief-doc" aria-label="Project brief">
          <header>
            <h2 className="doc-title">{label} brief</h2>
            <hr className="doc-rule" />
            <p className="doc-sub">
              {assumed === 0
                ? 'Built from confirmed lines only'
                : `Built from ${confirmed} confirmed line${confirmed === 1 ? '' : 's'} and ${assumed} assumed by you`}
            </p>
          </header>

          {groups.map((group) => (
            <section key={group.id} className="brief-section">
              <h3>{sectionTitle(sections, group.id)}</h3>
              <ul>
                {group.rows.map((row) => (
                  <BriefRow
                    key={row.id}
                    row={row}
                    edit={edits[row.id]}
                    authorName={authorName}
                    onEdit={onEdit}
                    onReset={onReset}
                  />
                ))}
              </ul>
            </section>
          ))}

          <section className="brief-section brief-deliverables">
            <h3>Deliverables</h3>
            {deliverables.length === 0 ? (
              <p className="brief-tbc">None agreed yet: no line is confirmed or assumed.</p>
            ) : (
              <ul>
                {deliverables.map((item) => (
                  <li key={item.id} className="deliverable">
                    {item.text}
                    {item.assumed ? <span className="brief-tag tag-assumed">assumed</span> : null}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <p className="brief-note">Editing a confirmed line makes it your assumption.</p>

          <footer className="brief-doc-foot">
            <p>
              {TBC} means the client's message did not settle it. No price, hours or days are included in this
              brief.
            </p>
          </footer>
        </article>
      </div>

      <div className="actions">
        <button type="button" className="btn btn-primary" onClick={onNext}>
          Build the question lists
        </button>
        <span className="actions-hint">Two lists next: what to clarify, and what to decide.</span>
      </div>
    </main>
  )
}
