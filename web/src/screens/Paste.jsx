import { useMemo, useRef } from 'react'
import Limits from '../components/Limits.jsx'
import Mascot from '../components/Mascot.jsx'

const SAMPLE = 'Hi, need a website for my bakery\n\n3 or 4 pages, modern look\n\nquickly, budget friendly'

export default function Paste({
  text,
  onTextChange,
  projectType,
  onProjectTypeChange,
  checklists,
  maxChars,
  onCheck,
  onRecorded,
  busy,
  elapsed,
  error,
  suggested,
}) {
  const selected = checklists.find((entry) => entry.id === projectType)
  const itemCount = selected?.item_count ?? 20
  const over = text.length > maxChars
  const canRun = !busy && text.trim().length > 0 && !over
  const textareaRef = useRef(null)

  const counterClass = useMemo(() => (over ? 'paste-count is-over' : 'paste-count'), [over])

  function handleFillSample() {
    onTextChange(SAMPLE)
    requestAnimationFrame(() => {
      const el = textareaRef.current
      if (el) {
        el.focus()
        el.setSelectionRange(SAMPLE.length, SAMPLE.length)
      }
    })
  }

  return (
    <main className="screen screen-paste">
      <div className="paste-layout">
        <div className="paste-main">
          <div className="hero-head">
            <h1 className="paste-title">
              Paste a client message to check the decisions it leaves open.
            </h1>
          </div>

          <p className="hero-lede">
            Existing tools summarise what the client said. BriefReady tells you what they never said.
          </p>

          <p className="hero-lead">
            A fixed checklist of {itemCount} decisions a project like this needs, run against the client's own
            words. Each one comes back Confirmed, Unclear or Missing, with their words beside it and one
            question for every decision they never raised.
          </p>

          <section className="card paste-card" aria-labelledby="paste-heading">
            <div className="paste-card-head">
              <h2 id="paste-heading" className="card-label">
                The client's message, exactly as it arrived
              </h2>
              <button
                type="button"
                className="link-quiet"
                onClick={handleFillSample}
                disabled={busy}
              >
                Try a sample request
              </button>
            </div>

            <div className="paste-field">
              <label className="visually-hidden" htmlFor="client-message">
                Client message
              </label>
              <textarea
                ref={textareaRef}
                id="client-message"
                className={over ? 'paste-area is-over' : 'paste-area'}
                value={text}
                onChange={(event) => onTextChange(event.target.value)}
                placeholder="Paste the client's message here"
                rows={7}
                aria-describedby="paste-help"
                spellCheck="false"
              />
              <span id="paste-help" className={counterClass}>
                {text.length.toLocaleString()} / {maxChars.toLocaleString()}
                {over ? ' — trim it, or the check will not run' : ''}
              </span>
            </div>

            <fieldset className="chips">
              <legend className="field-label">Project type</legend>
              <div className="chip-row">
                {checklists.map((entry) => {
                  const isSelected = entry.id === projectType
                  return (
                    <button
                      key={entry.id}
                      type="button"
                      className={`chip ${isSelected ? 'is-selected' : ''}`}
                      aria-pressed={isSelected}
                      onClick={() => onProjectTypeChange(entry.id)}
                      title={entry.description}
                    >
                      {entry.label}
                      {suggested === entry.id && !isSelected ? (
                        <span className="chip-hint">suggested</span>
                      ) : null}
                    </button>
                  )
                })}
              </div>
              {selected ? (
                <p className="chip-note">
                  {selected.item_count} decisions in {selected.sections.length} sections. The checklist is a
                  data file: adding a project type is adding a file, not editing code.
                </p>
              ) : null}
            </fieldset>

            <div className="paste-actions">
              <button type="button" className="btn btn-primary" onClick={onCheck} disabled={!canRun}>
                {busy ? `Checking ${itemCount} decisions… ${elapsed}s` : 'Review this request'}
              </button>
              <button type="button" className="link-quiet" onClick={onRecorded} disabled={busy}>
                see it on a real request
              </button>
            </div>

            {busy ? (
              <div className="progress" role="status" aria-live="polite">
                <div className="progress-bar" aria-hidden="true" />
                <p>
                  One batched call, {itemCount} decisions in it. This usually takes five to fifteen seconds.
                </p>
              </div>
            ) : null}

            {error ? (
              <div className="note note-error" role="alert">
                <strong>The check did not run.</strong>
                <p>{error}</p>
              </div>
            ) : null}

            <p className="paste-footnote">
              The recorded example is the Round 1 plan's own bakery message, replayed from a saved model
              response with no API key. The statuses are computed by the same engine. Nothing is stored.
            </p>

            <Mascot variant="peek" state={busy ? 'thinking' : 'idle'} className="paste-mascot" />
          </section>

          <Limits />
        </div>

        <aside className="stats" aria-label="The checklist at a glance">
          <div className="stat">
            <span className="stat-num">{itemCount}</span>
            <span className="stat-label">Decisions</span>
          </div>
          <div className="stat">
            <span className="stat-num">4</span>
            <span className="stat-label">Screens</span>
          </div>
          <div className="stat">
            <span className="stat-num">3</span>
            <span className="stat-label">Statuses</span>
          </div>
        </aside>
      </div>

      <div className="paste-strip">
        <span>No account</span>
        <span>Nothing stored</span>
        <span>The checklist is in the repo</span>
      </div>
    </main>
  )
}
