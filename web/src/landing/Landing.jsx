import { useEffect, useLayoutEffect } from 'react'
import Momo from './Momo.jsx'
import './landing.css'

/* The landing page at "/". The tool itself lives at /app and is untouched by
   anything in this file.

   Ground is deep green throughout; every card, table and panel is cream sitting
   inside it. L1 and L5 of the mockups set that rule; L2 to L4 were drawn on
   cream, so their layouts are kept and their surfaces inverted.

   This is the product page a customer reads, not a competition entry: nothing
   here names a round, a submission or an event except the one optional credit
   line at the very bottom, which is a single element that can be dropped. */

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

const STEPS = TABLE_ROWS.slice(0, 4)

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

const WHO = [
  {
    title: 'Freelance designers and developers',
    body: 'A paragraph and a deadline arrive, and the scope is yours to guess. The guesses get made after the quote.',
  },
  {
    title: 'Studios of two or three',
    body: 'Nobody has a free afternoon to write the brief, so the brief gets written once the work has started.',
  },
  {
    title: 'Agencies',
    body: 'The person who took the call is not on the build. Their questions arrive in week three, as change requests.',
  },
]

const GETS = [
  {
    label: 'Every decision, marked',
    body: 'Confirmed, Unclear or Missing, with the client\u2019s own words beside each line and the place they said it.',
  },
  {
    label: 'One question per open decision',
    body: 'Split into what to clarify and what to decide, each with a proposed default you can take or change.',
  },
  {
    label: 'The kind of work, read',
    body: 'Paste the message and the kind of work is named for you, with the full list of kinds one click behind it.',
  },
  {
    label: 'A brief that leaves the app',
    body: 'Print it, send the open questions as a mail draft, or share a link that carries the brief and stores nothing.',
  },
]

const CLAIMS = [
  'This checklist is not an industry standard. It is our judgement, drawn from published reports and working briefs.',
  'Missing means this text did not mention it. It does not mean the client does not need it.',
  'Confirmed means these are their words. Agreement is what the question list is for.',
  'It does not price the work. There is no estimate of cost, hours or days anywhere in it.',
]

const FOOTER = [
  'no sign-up, only what you save',
  '18 kinds of work, 303 decisions',
  'built by Nitish Prabagaran',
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

  useLayoutEffect(() => {
    const root = document.documentElement
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches

    if (reduced) {
      root.classList.remove('l-motion')
      return undefined
    }

    root.classList.add('l-motion')

    const reveal = Array.from(
      document.querySelectorAll('.l-kicker, .l-h2, .l-body, .l-get-row, .l-claims li, .l-table tbody tr, .l-end-inner')
    )
    reveal.forEach((el, i) => {
      el.setAttribute('data-reveal', '')
      el.style.setProperty('--i', String(i % 5))
    })

    const bar = document.querySelector('[data-progress]')
    const scrolly = document.querySelector('[data-scrolly]')
    const steps = Array.from(document.querySelectorAll('[data-step]'))
    const phrases = Array.from(document.querySelectorAll('[data-phrase]'))
    const count = document.querySelector('[data-count]')
    const hscroll = document.querySelector('[data-hscroll]')
    const track = document.querySelector('[data-track]')
    const heroCopy = document.querySelector('.l-hero-copy')
    const heroMomo = document.querySelector('.l-hero-momo')

    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return
          entry.target.classList.add('is-in')
          io.unobserve(entry.target)
        })
      },
      { rootMargin: '0px 0px -10% 0px', threshold: 0.08 }
    )
    reveal.forEach((el) => io.observe(el))

    const clamp = (v, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v))
    let queued = false

    const paint = () => {
      queued = false
      const y = window.scrollY
      const vh = window.innerHeight
      const wide = window.innerWidth > 900

      if (bar) {
        const max = document.documentElement.scrollHeight - vh
        bar.style.transform = `scaleX(${max > 0 ? clamp(y / max).toFixed(4) : 0})`
      }

      if (wide && heroCopy && heroMomo && y < vh * 1.4) {
        const p = clamp(y / vh)
        heroCopy.style.transform = `translate3d(0, ${(p * -16).toFixed(2)}px, 0)`
        heroMomo.style.transform = `translate3d(0, ${(p * 80).toFixed(2)}px, 0)`
      } else if (heroCopy && heroMomo) {
        heroCopy.style.transform = ''
        heroMomo.style.transform = ''
      }

      if (wide && scrolly && steps.length) {
        const r = scrolly.getBoundingClientRect()
        const span = r.height - vh
        const p = span > 0 ? clamp(-r.top / span) : 0
        const idx = Math.min(steps.length - 1, Math.floor(p * steps.length))
        steps.forEach((el, i) => el.classList.toggle('is-on', i === idx))
        phrases.forEach((el, i) => el.classList.toggle('is-on', i === idx))
        if (count) count.textContent = `0${idx + 1} / 0${steps.length}`
      }

      if (wide && hscroll && track) {
        const r = hscroll.getBoundingClientRect()
        const span = r.height - vh
        const p = span > 0 ? clamp(-r.top / span) : 0
        const travel = Math.max(0, track.scrollWidth - window.innerWidth + 80)
        track.style.transform = `translate3d(${(-p * travel).toFixed(2)}px, 0, 0)`
      } else if (track) {
        track.style.transform = ''
      }
    }

    const measure = () => {
      if (!hscroll || !track) return
      if (window.innerWidth <= 900) {
        hscroll.style.height = ''
        return
      }
      const travel = Math.max(0, track.scrollWidth - window.innerWidth + 80)
      hscroll.style.height = `${window.innerHeight + travel}px`
    }

    const onResize = () => {
      measure()
      onScroll()
    }

    const onScroll = () => {
      if (queued) return
      queued = true
      requestAnimationFrame(paint)
    }

    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onResize)
    measure()
    paint()
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(() => {
        measure()
        paint()
      })
    }

    return () => {
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', onResize)
      io.disconnect()
      root.classList.remove('l-motion')
    }
  }, [])

  return (
    <div className="landing">
      <div className="l-progress" data-progress aria-hidden="true" />

      <header className="l-top">
        <a className="l-word" href="/">
          BriefReady
        </a>
        <nav className="l-top-nav" aria-label="Sections">
          <a className="l-nav-link" href="#how">
            How it works
          </a>
          <a className="l-nav-link" href="#what">
            What you get
          </a>
        </nav>
        <a className="l-pill l-pill-outline l-top-cta" href="/app">
          Open the tool
        </a>
      </header>

      <main style={{ display: 'contents' }}>
      <section className="l-hero">
        <div className="l-hero-copy">
          <div className="l-hero-tags" aria-hidden="true">
            <span className="l-tag l-tag-olive">18 kinds of work</span>
            <Arrow
              className="l-arrow-a"
              d="M6 6 C 10 34, 30 52, 62 58"
              head="M52 48 L 63 58 L 49 62"
            />
            <span className="l-tag l-tag-ghost">every line quoted</span>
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

      <section className="l-problem" id="problem">
        <div className="l-problem-top">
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

          <div className="l-problem-count">
            <p className="l-count-n">
              <span>1</span>
              <i>/ 20</i>
            </p>
            <p className="l-count-cap">decisions behind four lines of a message</p>
            <p className="l-count-note">
              The table below lists five of the twenty, with what happens if you guess them.
            </p>
          </div>
        </div>

        <div className="l-scrolly" data-scrolly>
          <div className="l-scrolly-pin">
            <div className="l-scrolly-top">
              <span className="l-scrolly-label">Reading the message</span>
              <span className="l-scrolly-count" data-count>01 / 04</span>
            </div>

            <div className="l-quote">
              <p className="l-quote-label">The client’s message</p>
              <p className="l-quote-text">
                {'Hi, need a website for my bakery\n\n'}
                <mark className="l-phrase" data-phrase="0">3 or 4 pages</mark>
                {', '}
                <mark className="l-phrase" data-phrase="1">modern look</mark>
                {'\n\n'}
                <mark className="l-phrase" data-phrase="2">quickly</mark>
                {', '}
                <mark className="l-phrase" data-phrase="3">budget friendly</mark>
              </p>
            </div>

            <div className="l-steps">
              {STEPS.map((s, i) => (
                <div className="l-step" data-step={i} key={s.id}>
                  <span className="l-step-id">{s.id}</span>
                  <p className="l-step-n">{String(i + 1).padStart(2, '0')}</p>
                  <p className="l-step-said">“{s.said}”</p>
                  <p className="l-step-h">{s.decision}</p>
                  <p className="l-step-body">{s.guess}</p>
                </div>
              ))}
            </div>

            <div className="l-scrolly-foot">
              <span>One of the twenty is not even hinted at: who writes the words.</span>
              <span>Five of the twenty, below.</span>
            </div>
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

      <section className="l-rules" id="how">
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

      <section className="l-who">
        <p className="l-kicker">Who it is for</p>
        <h2 className="l-h2 l-h2-wide l-who-h">
          For the person who starts{' '}
          <br className="l-br" />
          from a message.
        </h2>
        <p className="l-body l-who-lede">
          BriefReady is for the people who take the work and own the scope: the freelancer, the studio with no spare
          afternoon, the one person in an agency who writes the brief.
        </p>

        <div className="l-who-grid">
          {WHO.map((card) => (
            <article className="l-who-card" key={card.title}>
              <h3 className="l-who-title">{card.title}</h3>
              <p className="l-who-body">{card.body}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="l-get" id="what">
        <p className="l-kicker">What you get</p>
        <h2 className="l-h2 l-h2-wide">
          A brief you can send
          <br />
          before you quote.
        </h2>

        <dl className="l-get-panel">
          {GETS.map((row) => (
            <div className="l-get-row" key={row.label}>
              <dt className="l-get-label">{row.label}</dt>
              <dd className="l-get-body">{row.body}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="l-screens">
        <p className="l-kicker">What it looks like</p>
        <h2 className="l-h2">Four screens, one session, no login.</h2>

        <div className="l-frames-wrap" data-hscroll>
          <div className="l-frames-pin">
          <Momo pose="peek" className="l-frames-momo" label="Momo, the BriefReady mascot, peeking over the screens. Press to make it blink." />

            <div className="l-frames" data-track tabIndex={0} role="region" aria-label="Product screens">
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
        </div>

        <div className="l-screens-cta">
          <a className="l-pill l-pill-cream l-pill-lg" href="/app">
            Open the tool
          </a>
        </div>
      </section>

      <section className="l-limits">
        <div className="l-limits-copy">
          <p className="l-kicker">What it does not do</p>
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

      <section className="l-end">
        <div className="l-end-inner">
          <h2 className="l-h2 l-end-h">
            Paste the request.
            <br />
            See what it never said.
          </h2>
          <div className="l-actions l-end-actions">
            <a className="l-pill l-pill-cream l-pill-lg" href="/app">
              Open BriefReady
            </a>
            <a className="l-link" href="/app?example=1">
              see it on a real request
            </a>
          </div>
          <p className="l-end-note">No sign-up, only what you save. One sheet, one session.</p>
        </div>
      </section>
      </main>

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
        {/* Optional, and the only mention of the event anywhere on the page.
            Delete this one paragraph and the page carries no trace of it. */}
        <p className="l-credit">Built for CodeWarriors India 2026.</p>
      </footer>
    </div>
  )
}
