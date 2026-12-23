import { useEffect } from 'react'
import Momo from './Momo.jsx'
import './landing.css'

/* The landing page at "/". The tool itself lives at /app and is untouched by
   anything in this file.

   Ground is deep green throughout; every card, table and panel is cream sitting
   inside it. L1 and L5 of the mockups set that rule; L2 to L4 were drawn on
   cream, so their layouts are kept and their surfaces inverted. */

const TABLE_ROWS = [
  {
    said: '3 or 4 pages',
    id: 'A3',
    decision: 'Which pages exist',
    guess: 'Four pages get built because four is the larger number, and the shop page arrives as a change request after launch.',
  },
  {
    said: 'modern look',
    id: 'A4',
    decision: 'Visual direction',
    guess: 'You pick the look yourself, so the first review meeting is about taste instead of content.',
  },
  {
    said: 'quickly',
    id: 'C8',
    decision: 'What date it must be live',
    guess: 'You set the date yourself, so a slip becomes your failure rather than a shared plan.',
  },
  {
    said: 'budget friendly',
    id: 'D11',
    decision: 'Budget range',
    guess: 'You quote against your own guess at the scope, and the scope moves after the number is agreed.',
  },
  {
    said: null,
    id: 'B5',
    decision: 'Who writes the text',
    guess: 'You write the copy for free, or the build stalls waiting for words nobody was assigned.',
  },
]

const RULES = [
  {
    n: '1',
    tag: 'no quote, no claim',
    title: 'Evidence or nothing',
    body: 'A line is confirmed only when the client\u2019s own words are attached to it and found character for character in what they pasted. No quote, no claim.',
  },
  {
    n: '2',
    tag: 'define it',
    title: 'Unclear is not Missing',
    body: 'A vague word gets a question that asks them to define it. An absent decision gets a default and one question instead.',
  },
  {
    n: '3',
    tag: 'your name on it',
    title: 'Editing demotes',
    body: 'Change a confirmed line and it stops being the client\u2019s words and becomes your assumption, with your name on it.',
  },
]

const CLAIMS = [
  'This checklist is not an industry standard. It is our judgement, and it is editable in the repository.',
  'Missing means this text did not mention it. It does not mean the client does not need it.',
  'Confirmed means these are their words. Agreement is what the question list is for.',
  'It does not price the work. There is no estimate of cost, hours or days anywhere in it.',
]

const FOOTER = [
  'Nitish Prabagaran, solo entry',
  'CodeWarriors India 2026, Round 2',
  'the checklist is a data file',
  'no account, nothing stored',
]

const REVIEW_ROWS = [
  ['CONFIRMED', 'is-ok'],
  ['UNCLEAR', 'is-unclear'],
  ['MISSING', 'is-missing'],
  ['CONFIRMED', 'is-ok'],
  ['UNCLEAR', 'is-unclear'],
]

function Arrow({ className, d, head }) {
  return (
    <svg className={`l-arrow ${className}`} viewBox="0 0 120 70" fill="none" aria-hidden="true">
      <path d={d} stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" />
      <path d={head} stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" />
    </svg>
  )
}

function Frame({ title, children, caption, className = '' }) {
  return (
    <figure className={`l-frame ${className}`}>
      <div className="l-frame-card" aria-hidden="true">
        <div className="l-frame-bar">
          <span className="l-frame-word">BriefReady</span>
          <span className="l-frame-pill">ROUND 2</span>
          <span className="l-frame-dots">
            <i />
            <i />
            <i />
          </span>
        </div>
        <div className="l-frame-body">{children}</div>
      </div>
      <figcaption className="l-frame-cap">{caption}</figcaption>
    </figure>
  )
}

function Dashes({ widths }) {
  return (
    <span className="l-dashes">
      {widths.map((w, i) => (
        <i key={i} style={{ width: `${w}%` }} />
      ))}
    </span>
  )
}

export default function Landing() {
  useEffect(() => {
    document.body.classList.add('is-landing')
    return () => document.body.classList.remove('is-landing')
  }, [])

  return (
    <div className="landing">
      <header className="l-top">
        <a className="l-word" href="/">
          BriefReady
        </a>
        <span className="l-pill l-pill-outline l-pill-sm">ROUND 2</span>
        <a className="l-pill l-pill-outline l-top-cta" href="/app">
          Open the tool
        </a>
      </header>

      <section className="l-hero">
        <div className="l-hero-copy">
          <div className="l-hero-tags" aria-hidden="true">
            <span className="l-tag l-tag-olive">20 decisions</span>
            <Arrow
              className="l-arrow-a"
              d="M6 6 C 10 34, 30 52, 62 58"
              head="M52 48 L 63 58 L 49 62"
            />
            <span className="l-tag l-tag-ghost">0 accounts</span>
            <Arrow
              className="l-arrow-b"
              d="M96 6 C 88 34, 70 50, 40 56"
              head="M50 46 L 39 56 L 53 60"
            />
          </div>

          <h1 className="l-h1">
            <span>Paste the request.</span>
            <span>
              Get the <em className="l-block">questions</em>
            </span>
            <span>it never answered.</span>
          </h1>

          <p className="l-lede">
            Existing tools summarise what the client said. BriefReady tells you what they never said.
          </p>

          <div className="l-actions">
            <a className="l-pill l-pill-cream l-pill-lg" href="/app">
              Open BriefReady
            </a>
            <a className="l-link" href="/app?example=1">
              see it on a real request
            </a>
          </div>
        </div>

        <Momo pose="peek" className="l-hero-momo" label="Momo, the BriefReady mascot, peeking over the edge. Press to make it blink." />
      </section>

      <section className="l-problem">
        <div className="l-problem-top">
          <div className="l-quote">
            <p className="l-quote-label">The client’s message</p>
            <p className="l-quote-text">
              {'Hi, need a website for my bakery\n\n3 or 4 pages, modern look\n\nquickly, budget friendly'}
            </p>
          </div>

          <div className="l-problem-copy">
            <p className="l-kicker">The problem</p>
            <h2 className="l-h2">The request answers one of twenty decisions.</h2>
            <p className="l-body">
              Four lines arrive. They say what the client wants built and nothing about how it gets decided: no page
              list, no owner for the words, no date, no price.
            </p>
            <p className="l-body">
              Every blank below is a decision someone has to make. Made without asking, it is your assumption wearing
              the client’s name.
            </p>
          </div>
        </div>

        <div className="l-table-row">
          <table className="l-table">
            <thead>
              <tr>
                <th scope="col">What the request said</th>
                <th scope="col">The decision it leaves open</th>
                <th scope="col">If you guess it</th>
              </tr>
            </thead>
            <tbody>
              {TABLE_ROWS.map((row) => (
                <tr key={row.id}>
                  <td data-label="What the request said">
                    {row.said ? (
                      <span className="l-mark">{row.said}</span>
                    ) : (
                      <span className="l-notsaid">nothing in the message</span>
                    )}
                  </td>
                  <td data-label="The decision it leaves open">
                    <span className="l-cell-id">{row.id}</span>
                    {row.decision}
                  </td>
                  <td data-label="If you guess it">{row.guess}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Momo pose="point" className="l-table-momo" label="Momo, the BriefReady mascot, pointing at the table. Press to make it blink." />
        </div>
      </section>

      <section className="l-rules">
        <p className="l-kicker">How it works</p>
        <h2 className="l-h2 l-h2-wide">
          Three rules the
          <br />
          product follows.
        </h2>

        <div className="l-rules-grid">
          {RULES.map((rule) => (
            <article className="l-rule" key={rule.n}>
              <span className="l-rule-tag">{rule.tag}</span>
              <span className="l-rule-num">{rule.n}</span>
              <h3 className="l-rule-title">{rule.title}</h3>
              <p className="l-rule-body">{rule.body}</p>
            </article>
          ))}
        </div>

        <Momo pose="check" className="l-rules-momo" label="Momo, the BriefReady mascot, holding a ticked box. Press to make it blink." />
      </section>

      <section className="l-screens">
        <p className="l-kicker">What it looks like</p>
        <h2 className="l-h2">Four screens, one session, no login.</h2>

        <div className="l-frames-wrap">
          <Momo pose="peek" className="l-frames-momo" label="Momo, the BriefReady mascot, peeking over the screens. Press to make it blink." />

          <div className="l-frames">
            <Frame caption="PASTE" className="is-a">
              <h4 className="l-frame-h">Paste the client request</h4>
              <div className="l-frame-field">
                <Dashes widths={[92, 88, 74]} />
                <span className="l-frame-caret" />
              </div>
              <div className="l-frame-btn">Analyse</div>
            </Frame>

            <Frame caption="REVIEW" className="is-b">
              <ul className="l-frame-rows">
                {REVIEW_ROWS.map(([word, cls], i) => (
                  <li key={i}>
                    <span className={`l-frame-box${cls === 'is-ok' ? ' is-ticked' : ''}`} />
                    <span className="l-frame-line" />
                    <span className={`l-frame-tag ${cls}`}>{word}</span>
                  </li>
                ))}
              </ul>
            </Frame>

            <Frame caption="BRIEF" className="is-c">
              <h4 className="l-frame-h">The Brief</h4>
              <Dashes widths={[96, 90, 94, 82, 96, 88, 92, 64]} />
            </Frame>

            <Frame caption="QUESTIONS" className="is-d">
              <div className="l-frame-cols">
                <div className="l-frame-col">
                  <p className="l-frame-colhead">CLARIFY THESE</p>
                  <ul className="l-frame-rows is-plain">
                    {[0, 1, 2].map((i) => (
                      <li key={i}>
                        <span className="l-frame-box" />
                        <span className="l-frame-line" />
                      </li>
                    ))}
                  </ul>
                </div>
                <div className="l-frame-col">
                  <p className="l-frame-colhead">DECIDE THESE</p>
                  <ul className="l-frame-rows is-plain">
                    {[0, 1, 2].map((i) => (
                      <li key={i}>
                        <span className="l-frame-box" />
                        <span className="l-frame-line" />
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </Frame>
          </div>
        </div>

        <div className="l-screens-cta">
          <a className="l-pill l-pill-cream l-pill-lg" href="/app">
            Open the tool
          </a>
        </div>
      </section>

      <section className="l-limits">
        <div className="l-limits-copy">
          <p className="l-kicker">What this tool does not claim</p>
          <ul className="l-claims">
            {CLAIMS.map((line) => (
              <li key={line}>
                <span className="l-claim-rule" aria-hidden="true" />
                <span>{line}</span>
              </li>
            ))}
          </ul>
        </div>
        <Momo pose="wave" className="l-limits-momo" label="Momo, the BriefReady mascot, waving. Press to make it blink." />
      </section>

      <footer className="l-foot">
        <div className="l-foot-row">
          {FOOTER.map((item, i) => (
            <span className="l-foot-cell" key={item}>
              {i > 0 ? <span className="l-foot-sep" aria-hidden="true" /> : null}
              <span className="l-foot-item">{item}</span>
            </span>
          ))}
          <a className="l-pill l-pill-outline l-foot-cta" href="/app">
            Open BriefReady
          </a>
        </div>
      </footer>
    </div>
  )
}
