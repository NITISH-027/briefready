import CopyButton from '../components/CopyButton.jsx'
import Limits from '../components/Limits.jsx'
import { bothListsText, questionsText, splitQuestions } from '../lib/brief.js'

function QuestionList({ kind, title, blurb, rows, emptyText }) {
  const text = questionsText(kind, rows)
  return (
    <section className={`q-card question-${kind}`} aria-labelledby={`list-${kind}`}>
      <header className="q-head">
        <h2 id={`list-${kind}`} className="q-title">
          {title}
        </h2>
        <span className="q-count">{rows.length}</span>
      </header>
      <p className="q-blurb">{blurb}</p>

      {rows.length === 0 ? (
        <p className="q-empty">{emptyText}</p>
      ) : (
        <ol className="q-items question-items">
          {rows.map((row) => (
            <li key={row.id} className="q-item question-item">
              <p className="q-id">
                {row.id} · {row.decision}
              </p>
              <p className="q-text question-text">{row.question}</p>
              {kind === 'clarify' && row.span ? (
                <p className="q-quote question-quote">You said: "{row.span}"</p>
              ) : null}
              <p className="q-default question-default">
                <span className="mini-label">Default if it stays open</span>
                {row.default}
              </p>
            </li>
          ))}
        </ol>
      )}

      <div className="q-actions">
        <CopyButton
          text={text}
          label={kind === 'clarify' ? 'Copy the clarify list' : 'Copy the decide list'}
          ariaLabel={kind === 'clarify' ? 'Copy the clarify list' : 'Copy the decide list'}
          className="btn btn-quiet"
          copiedLabel="List copied"
        />
      </div>
    </section>
  )
}

export default function Questions({ run, onBack }) {
  const { clarify, decide } = splitQuestions(run)
  const both = bothListsText(clarify, decide)

  return (
    <main className="screen screen-questions">
      <h1 className="visually-hidden">Questions: two lists to send before you quote</h1>

      <div className="questions-grid">
        <QuestionList
          kind="clarify"
          title="Clarify these"
          blurb="They said something, and it needs defining before you can build it."
          rows={clarify}
          emptyText="Nothing in this request was too vague to build from."
        />
        <QuestionList
          kind="decide"
          title="Decide these"
          blurb="They never raised it. Each one carries the default you will otherwise assume."
          rows={decide}
          emptyText="The request settled every decision on this checklist."
        />
      </div>

      <div className="q-both">
        <CopyButton text={both} label="Copy both lists" className="btn btn-primary" copiedLabel="Both copied" />
      </div>

      <p className="screen-foot">
        BriefReady stops here. It cannot send anything, and it has no way to reach the client. The sending is
        yours.
      </p>

      <div className="actions">
        <button type="button" className="btn btn-quiet" onClick={onBack}>
          Back to the brief
        </button>
      </div>

      <Limits />
    </main>
  )
}
