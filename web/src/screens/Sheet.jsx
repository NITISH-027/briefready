import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import POSE_MANIFEST from '../lib/poses.json'
import { briefText } from '../lib/brief.js'
import { answerOf, markOf, tallyOf } from '../lib/marks.js'
import { mailtoLinks } from '../lib/mailto.js'

const STATIONS = [
  { key: 'paste', n: '01', label: 'PASTE' },
  { key: 'annotate', n: '02', label: 'ANNOTATE' },
  { key: 'resolve', n: '03', label: 'RESOLVE' },
  { key: 'send', n: '04', label: 'SEND' },
]

/* The letter area never gets shorter than this, so a two line request still
   reads as a page with margins instead of a cramped strip. */
/* How far the open card sits below the slot the layout gave it. The column
   reserves this as well, so the card never covers the next note. */
const CARD_DROP = 50
const MIN_PAGE_HEIGHT = 220
/* How many chips the annotate margins hold before the rest wait behind a
   count. Six chips is about as tall as a short letter, so the page stops
   stretching to fit a long list of notes. */
const ANNOTATE_NOTE_CAP = 6
const MAX_PAGE_HEIGHT = 2400

const SAMPLES = [
  {
    label: 'Vague SaaS redesign',
    text: 'Hey, we need a redesign of our SaaS dashboard. Something modern, not too heavy. We have a designer on the team but she is busy until next month. Can you send a quote?',
  },
  {
    label: 'Rushed mobile RFP',
    text: 'Looking for a developer for a mobile app for our gym. Members book classes, we take payment. Need it on both stores in six weeks for our opening.',
  },
  {
    label: 'Automation inquiry',
    text: 'We get about 200 supplier invoices a week by email. Someone types them into a sheet. Can this be automated? Budget is tight but the owner is keen.',
  },
]

/* A decision's margin label: one or two words in caps, never past fourteen
   characters. Recorded rows carry theirs; a fresh run derives one. */
const LABEL_SKIP = new Set([
  'what', 'which', 'who', 'whom', 'whose', 'how', 'when', 'where', 'why', 'if',
  'the', 'a', 'an', 'this', 'that', 'these', 'those', 'it', 'its', 'they', 'them',
  'is', 'are', 'was', 'were', 'be', 'been', 'being', 'do', 'does', 'did', 'can',
  'could', 'should', 'must', 'will', 'would', 'may', 'might', 'shall', 'has', 'have',
  'and', 'or', 'of', 'to', 'for', 'in', 'on', 'at', 'by', 'with', 'from', 'as',
  'each', 'any', 'all', 'up', 'out', 'off', 'into', 'per', 'about', 'after', 'before',
  'writes', 'write', 'supplies', 'supply', 'owns', 'own', 'keeps', 'keep', 'signs',
  'sign', 'counts', 'count', 'happens', 'happen', 'checks', 'check', 'includes',
  'include', 'covers', 'cover', 'gets', 'get', 'needs', 'need', 'takes', 'take',
])

function shortLabel(decision) {
  const clean = (decision || '').trim()
  if (!clean) return ''
  const words = clean.toLowerCase().replace(/[^a-z0-9\s-]/g, ' ').split(/\s+/).filter(Boolean)
  const kept = words.filter((word) => !LABEL_SKIP.has(word))
  const first = kept[0] || words[0] || ''
  if (!first) return clean.toUpperCase()
  if (first.length <= 6 && kept[1] && `${first} ${kept[1]}`.length <= 14) {
    return `${first} ${kept[1]}`.toUpperCase()
  }
  return first.toUpperCase()
}

const labelOf = (row) => (row.label || row.item?.label || shortLabel(row.decision || row.question) || '').toUpperCase()

function spansOf(row) {
  const list = []
  if ((row.span || '').trim()) list.push(row.span.trim())
  if (Array.isArray(row.spans)) for (const extra of row.spans) if (extra && extra.trim()) list.push(extra.trim())
  return list
}

function phrasesOf(row) {
  const list = spansOf(row).map((text) => ({ text, underline: true }))
  const anchor = (row.anchor || '').trim()
  if (anchor && !list.some((item) => item.text === anchor)) list.push({ text: anchor, underline: false })
  return list
}

/* Cut the message into runs, marking every phrase a decision quoted, and every
   phrase a note points at without quoting it. */
function segmentsOf(source, rows) {
  if (!source) return []
  const lower = source.toLowerCase()
  const hits = []
  for (const row of rows) {
    for (const phrase of phrasesOf(row)) {
      const span = phrase.text
      let from = 0
      while (from <= lower.length) {
        const at = lower.indexOf(span.toLowerCase(), from)
        if (at === -1) break
        const overlaps = hits.some((hit) => at < hit.end && at + span.length > hit.start)
        if (!overlaps) {
          hits.push({ start: at, end: at + span.length, id: row.id, underline: phrase.underline })
          break
        }
        from = at + 1
      }
    }
  }
  hits.sort((a, b) => a.start - b.start)
  const out = []
  let cursor = 0
  for (const hit of hits) {
    if (hit.start > cursor) out.push({ text: source.slice(cursor, hit.start) })
    out.push({ id: hit.id, underline: hit.underline, text: source.slice(hit.start, hit.end) })
    cursor = hit.end
  }
  if (cursor < source.length) out.push({ text: source.slice(cursor) })
  return out
}

const STAMP_WORD = {
  confirmed: 'CONFIRMED',
  unclear: 'UNCLEAR',
  missing: 'NOT SAID',
}

function Stamp({ mark, name }) {
  const label =
    mark === 'assumed'
      ? `ASSUMED · ${(name || 'YOU').trim().slice(0, 10).toUpperCase()}`
      : STAMP_WORD[mark] || 'NOT SAID'
  return (
    <span className="stamp" data-mark={mark}>
      {label}
    </span>
  )
}

/* The masthead stations. The four stations are one brief read top to bottom, so
   they sit on one hairline as typewritten folio entries. The fifth leaf is not a
   step: it is every brief you have kept, so it stands apart past a tick, with the
   clerk in its pencil pose on the rule above it, the way a printer's mark sits on
   a title page. Once every seven seconds it taps the pencil down and back up: the
   one moving thing on the desk, and the only hint that the folio is kept, not read. Nothing is hidden behind a menu: every place in the product is a
   word on this line. */
function Stations({ stage, reachable, onGo, onOpenProfile }) {
  return (
    <nav className="stations" aria-label="Five stations of one folio">
      {STATIONS.map((station) => {
        const live = reachable.includes(station.key)
        return (
          <button
            key={station.key}
            type="button"
            className={`station${station.key === stage ? ' is-now' : ''}${live ? '' : ' is-locked'}`}
            onClick={() => live && onGo(station.key)}
            aria-current={station.key === stage ? 'step' : undefined}
          >
            <span className="station-n">{station.n}</span> {station.label}
          </button>
        )
      })}
      <button
        type="button"
        className="station station-own"
        onClick={onOpenProfile}
        title="Your briefs, profile and history"
      >
        <span className="folio-tick" aria-hidden="true" />
        <span className="clerk-mark" aria-hidden="true">
          <img className="clerk-tap clerk-tap-a" src="/mascot/clerk-tap-1.png" alt="" />
          <img className="clerk-tap clerk-tap-b" src="/mascot/clerk-tap-2.png" alt="" />
          <img className="clerk-tap clerk-tap-c" src="/mascot/clerk-tap-3.png" alt="" />
        </span>
        <span className="station-n">05</span>{' '}
        <span className="station-full">YOUR BRIEFS</span>
        <span className="station-short">BRIEFS</span>
      </button>
    </nav>
  )
}

const MASCOT_PARTS = {
  paste: ['body', 'pencil', 'clipboard'],
  annotate: ['body', 'magnifier'],
  resolve: ['body', 'stamp'],
  send: ['body', 'letter', 'envelope'],
}

/* Pose sheets: one row of poses cut by tools/slice_poses.py into a row sprite
   sheet plus a manifest at src/lib/poses.json. The player is one element per
   station whose background-position-x steps through the sheet, so poses snap
   with no interpolation and nothing is stacked. A station the manifest still
   holds as null keeps the layered cut as its fallback. */
const POSE_SETS = POSE_MANIFEST

/* His poses are drawn at his own size, so they play at 1:1: no resampling, no
   soft edges. If a sheet ever arrives at 2x, the slicer records a scale of 0.5
   (an exact half, still crisp). Steps are computed in display pixels so frames
   stay aligned whatever the scale. */
function poseGeometry(station, set) {
  const count = set.slots.length
  const scale = set.scale || 1
  const frameW = set.frameWidth * scale
  const frameH = set.frameHeight * scale
  const rest = Math.max(0, Math.min(count - 1, set.rest || 0))
  /* the canvas carries padding around the art: pull the box out by the measured
     insets so the feet land on the wrap's bottom line and the art's right edge
     on the wrap's right edge, the same seat the old cut-out art had */
  const footPad = (set.footPad || 0) * scale
  const rightInset = (set.rightInset || 0) * scale
  const artW = (set.artWidth || set.frameWidth) * scale
  return { count, scale, frameW, frameH, rest, footPad, rightInset, artW, sheetW: frameW * count }
}

/* A loop wraps back to the first pose; a hold plays the row once and stops on
   the last pose, which is what a reaction needs (the refusal stare). */
function poseCss(station, set) {
  const { count, sheetW, frameW } = poseGeometry(station, set)
  const run = `@keyframes pose-run-${station} { from { background-position-x: 0px } to { background-position-x: ${-sheetW}px } }`
  const hold = `@keyframes pose-hold-${station} { from { background-position-x: 0px } to { background-position-x: ${-(sheetW - frameW)}px } }`
  return `${run}\n${hold}`
}

const POSE_CSS = Object.entries(POSE_SETS)
  .filter(([, set]) => set && set.sheet && set.slots && set.slots.length)
  .map(([station, set]) => poseCss(station, set))
  .join('\n')

const POSE_HOLD = new Set(['refuse'])

function PoseSprite({ station }) {
  const set = POSE_SETS[station]
  const { count, frameW, frameH, rest, footPad, rightInset, artW, sheetW } = poseGeometry(station, set)
  const hold = POSE_HOLD.has(station)
  const restOffset = -rest * frameW
  return (
    <span
      className="pose-sprite"
      data-station={station}
      style={{
        width: `${frameW}px`,
        height: `${frameH}px`,
        marginBottom: `${-footPad}px`,
        marginRight: `${-rightInset}px`,
        '--art-w': `${artW}px`,
        backgroundImage: `url(${set.sheet})`,
        backgroundSize: `${sheetW}px ${frameH}px`,
        backgroundPositionY: '0px',
        animationName: `${hold ? 'pose-hold' : 'pose-run'}-${station}`,
        animationDuration: `${set.loop}s`,
        animationDelay: `${set.delay}s`,
        animationTimingFunction: `steps(${hold ? count - 1 : count}, end)`,
        animationIterationCount: hold ? 1 : 'infinite',
        animationFillMode: hold ? 'forwards' : 'none',
        '--pose-rest': `${restOffset}px`,
      }}
    >
      <style dangerouslySetInnerHTML={{ __html: POSE_CSS }} />
    </span>
  )
}

function Mascot({ station }) {
  const set = POSE_SETS[station]
  if (set && set.sheet && set.slots && set.slots.length) {
    return (
      <span className="mascot-wrap has-pose" data-station={station} aria-hidden="true">
        <PoseSprite station={station} />
      </span>
    )
  }
  return (
    <span className="mascot-wrap" data-station={station} aria-hidden="true">
      <span className={`mascot mascot-${station}`}>
        {MASCOT_PARTS[station].map((part) => (
          <img
            key={part}
            className={`m-${part}`}
            src={`/mascot/${station}-${part}.png`}
            alt=""
            draggable="false"
          />
        ))}
        {station === 'annotate' ? <span className="m-glint" /> : null}
        {station === 'resolve' ? (
          <span className="m-spark">
            <i />
            <i />
            <i />
          </span>
        ) : null}
      </span>
    </span>
  )
}

import { extractImage } from '../lib/api.js'

/* ---------------------------------------------------------------- station 01 */

function Intake({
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
  onRetry,
  suggested,
  kindChecking = false,
  picked,
  total,
  sections,
}) {
  const fieldRef = useRef(null)
  const fileRef = useRef(null)
  const [pickerOpen, setPickerOpen] = useState(false)
  const [imgBusy, setImgBusy] = useState(false)
  const [imgNotice, setImgNotice] = useState(null)
  const [dragActive, setDragActive] = useState(false)

  async function handleImageFile(file) {
    if (!file || !file.type || !file.type.startsWith('image/')) return
    setImgBusy(true)
    setImgNotice(null)
    try {
      const result = await extractImage(file)
      if (result?.readable && result.text) {
        onTextChange(result.text)
        setImgNotice(null)
        fieldRef.current?.focus()
      } else {
        setImgNotice(
          result?.reason ||
            "Couldn't read that screenshot cleanly — paste or type the message below.",
        )
        fieldRef.current?.focus()
      }
    } catch (err) {
      setImgNotice(
        err?.message ||
          "Couldn't read that screenshot cleanly — paste or type the message below.",
      )
      fieldRef.current?.focus()
    } finally {
      setImgBusy(false)
    }
  }

  function handlePaste(event) {
    const items = event.clipboardData?.items || []
    for (const item of items) {
      if (item.type && item.type.startsWith('image/')) {
        const file = item.getAsFile()
        if (file) {
          event.preventDefault()
          handleImageFile(file)
          return
        }
      }
    }
  }

  function handleDrop(event) {
    event.preventDefault()
    setDragActive(false)
    const file = event.dataTransfer?.files?.[0]
    if (file && file.type && file.type.startsWith('image/')) {
      handleImageFile(file)
    }
  }
  const label = checklists.find((entry) => entry.id === projectType)?.label || projectType
  const names = sections.length
    ? sections.slice(0, 4).map((section) => section.title.toLowerCase())
    : ['scope', 'content', 'ownership', 'launch']
  const scopeLine = `Inspecting ${total || 20} ${String(label).toLowerCase()} decisions: ${names.join(', ')}.`
  /* "There is no project request in this message" is guidance for the person
     pasting, so the sheet makes room for it instead of letting it hang off the
     paper. */
  const isNotice = Boolean(error) && /no project request/i.test(error)
  /* Two beats, both from his sheets: the refusal plays once and holds the
     crossed-arms stare, then the escalation loops under it, olive smoke turning
     red, so the anger keeps breathing instead of freezing on one frame. */
  const [hot, setHot] = useState(false)
  useEffect(() => {
    if (!isNotice) {
      setHot(false)
      return undefined
    }
    const timer = setTimeout(() => setHot(true), 900)
    return () => clearTimeout(timer)
  }, [isNotice])

  useEffect(() => {
    function onKey(event) {
      if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
        event.preventDefault()
        if (text.trim() && !busy) onCheck()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [text, busy, onCheck])

  return (
    <section className={`stage stage-paste${isNotice ? ' has-notice' : ''}`}>
      <div
        className={`sheet paste-sheet${dragActive ? ' is-drag' : ''}`}
        onDragOver={(event) => {
          event.preventDefault()
          setDragActive(true)
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={handleDrop}
      >
        <InkDefs />
        <Texture />
        <div className="sheet-head">
          <h1 className="sheet-label is-plain">The client's message</h1>
          <span className="sheet-rule" aria-hidden="true" />
        </div>
        <p className="paste-hint">paste the raw email, Slack DM, brief, or a screenshot.</p>

        <textarea
          id="client-message"
          ref={fieldRef}
          className="paste-field"
          value={text}
          maxLength={maxChars}
          onChange={(event) => onTextChange(event.target.value)}
          onPaste={handlePaste}
          placeholder={'Hi, can you help build a website for my business?\nI’m looking for something modern and clean.'}
          spellCheck="false"
          aria-label="The client's message"
        />

        <input
          ref={fileRef}
          id="screenshot-upload"
          type="file"
          accept="image/png,image/jpeg,image/webp"
          className="visually-hidden"
          aria-label="Upload a screenshot of the client's message"
          onChange={(event) => {
            const file = event.target.files?.[0]
            if (file) handleImageFile(file)
            event.target.value = ''
          }}
        />

        <div className="paste-meta">
          <span>{text.trim() ? `${text.trim().split(/\s+/).length} words` : 'Nothing pasted yet'}</span>
          <span>
            {text.length} / {maxChars}
          </span>
        </div>

        <div className="chips">
          {SAMPLES.map((sample) => (
            <button
              key={sample.label}
              type="button"
              className="chip"
              onClick={() => {
                onTextChange(sample.text)
                fieldRef.current?.focus()
              }}
            >
              {sample.label}
            </button>
          ))}
        </div>

        {/* One line instead of a tray of eighteen. The kind is detected from the
            message, named here, and one click away from being changed, which is
            what keeps a wrong guess visible rather than silent. */}
        <div className="kind-line">
          <span className="kind-said">{suggested ? 'Detected' : 'Kind of work'}</span>
          <span className="kind-name">{label}</span>
          <button
            type="button"
            className="kind-change"
            aria-expanded={pickerOpen}
            onClick={() => setPickerOpen((open) => !open)}
          >
            {pickerOpen ? 'close' : 'change'}
          </button>
        </div>

        {pickerOpen ? (
          <div className="type-tray" role="group" aria-label="Kind of work">
            {checklists.map((entry) => (
              <button
                key={entry.id}
                type="button"
                className={`type-key${entry.id === projectType ? ' is-on' : ''}`}
                onClick={() => {
                  onProjectTypeChange(entry.id)
                  setPickerOpen(false)
                }}
              >
                {entry.label || entry.id}
              </button>
            ))}
          </div>
        ) : null}

        <div className="paste-foot">
          <p className="paste-scope">
            {scopeLine}
          </p>
          <div className="paste-actions">
            <button
              type="button"
              className="key-primary"
              onClick={onCheck}
              disabled={busy || imgBusy || kindChecking || !text.trim()}
            >
              {busy ? `Checking ${elapsed}s` : kindChecking ? 'Detecting kind…' : 'Check this request'}
            </button>
            <button
              type="button"
              className="quiet-link paste-image-btn"
              onClick={() => fileRef.current?.click()}
              disabled={busy || imgBusy}
            >
              {imgBusy ? 'Reading screenshot…' : 'upload a screenshot'}
            </button>
            <button type="button" className="quiet-link" onClick={onRecorded} disabled={busy || imgBusy}>
              see it on a real request.
            </button>
          </div>
                  </div>

        {imgNotice ? (
          <div className="paste-image-notice" role="status">
            <p>{imgNotice}</p>
          </div>
        ) : null}

        {error ? (
          <div
            className={`paste-error${isNotice ? ' is-notice' : ''}`}
            role="alert"
          >
            <p>{error}</p>
            <button type="button" className="quiet-link" onClick={onRetry}>
              Try again
            </button>
          </div>
        ) : null}
      </div>
      <Mascot station={isNotice ? (hot ? 'steam' : 'refuse') : 'paste'} />
    </section>
  )
}

/* ------------------------------------------- stations 02 and 03: one letter */

function Tally({ counts }) {
  return (
    <div className="tally" role="group" aria-label="Tally of decisions">
      {counts.map((entry, index) => (
        <span className="tally-cell" key={entry.key}>
          {index > 0 ? <span className="tally-rule" aria-hidden="true" /> : null}
          <span className="tally-key">
            <b>{entry.count}</b> {entry.label}
          </span>
        </span>
      ))}
    </div>
  )
}

function LetterSheet({
  run,
  sourceText,
  onCounts,
  edits,
  mode,
  onEdit,
  onReset,
  onGo,
  authorName,
  activeId,
  setActiveId,
  onCopy,
  copyState,
  onAuthorChange,
}) {
  const rows = run.rows
  const [showAllNotes, setShowAllNotes] = useState(false)
  const [showAllAsked, setShowAllAsked] = useState(false)
  const noteRows = useMemo(() => rows.filter((row) => spansOf(row).length || row.anchor), [rows])
  /* On annotate the margins hold the first six and the rest sit behind a
     count, so a short letter is never stretched by a long list of notes.
     Resolve always shows every note: there the answers are the page. */
  const cappedNotes = mode === 'annotate' && !showAllNotes
  const visibleNotes = cappedNotes ? noteRows.slice(0, ANNOTATE_NOTE_CAP) : noteRows
  const hiddenNotes = noteRows.length - visibleNotes.length

  /* One colour per decision, taken from its place in the checklist so a
     decision keeps the same colour on every screen and after a reload. The
     same tint washes the client's words in the letter and marks the note, so
     the two are matched by colour instead of by a drawn line. */
  const TINTS = ['#C8A951', '#C96F4A', '#7D9A72', '#8F7BA6', '#6F8FA6', '#B8834A', '#B06A72', '#5F8B84']
  const tintOf = (id) => {
    const at = rows.findIndex((item) => item.id === id)
    return TINTS[(at < 0 ? 0 : at) % TINTS.length]
  }

  /* One reading of the run, for both stations. Resolve used to mark every row
     that carried a written answer as confirmed, which is why the same run read
     1/4/15 on annotate and 14/3/3 on resolve. There is one rule now. */
  const marks = useMemo(() => {
    const map = {}
    for (const row of rows) map[row.id] = markOf(row, edits[row.id])
    return map
  }, [rows, edits])

  /* Counted over the whole checklist, so the tally is the same number on
     annotate, on resolve and in the brief, whatever the sheet chose to print. */
  const counts = useMemo(() => tallyOf(run.allRows || rows, edits), [run, rows, edits])
  /* The decisions the client said nothing about. A short letter leaves the
     page with room under it, and this is the honest thing to put there: the
     list of what still has to be asked. */
  const notMentioned = useMemo(() => {
    /* Counted over the whole checklist, like the tally, so the list agrees
       with the MISSING number beside it. */
    const pool = run.allRows || rows
    return pool.filter((row) => markOf(row, edits[row.id]) === 'missing')
  }, [run, rows, edits])
  /* The rail layout keeps the tally and the button outside the sheet, so the
     sheet hands its counts up rather than printing them itself. */
  useEffect(() => {
    if (onCounts) onCounts(counts)
  }, [counts, onCounts])
  const settled = counts[0].count
  /* One paragraph per blank line, so the gaps between them are set by the
     stylesheet rather than by an empty line box. */
  const paragraphs = useMemo(
    () => (sourceText || '').split(/\n\s*\n/).map((para) => segmentsOf(para, rows)),
    [sourceText, rows],
  )

  const [draft, setDraft] = useState('')
  const [answering, setAnswering] = useState(null)
  const areaRef = useRef(null)
  const [layout, setLayout] = useState({ height: 0, notes: {}, lines: [] })
  const [ready, setReady] = useState(false)

  /* The number in the margin is the note's place on the page: down the left
     column first, then down the right, so the notes read 1,2,3 however the
     phrases happen to fall. */
  const numbers = useMemo(() => {
    const entries = Object.entries(layout.notes)
    entries.sort((a, b) => {
      const sideA = a[1].side === 'left' ? 0 : 1
      const sideB = b[1].side === 'left' ? 0 : 1
      return sideA - sideB || a[1].y - b[1].y
    })
    const map = {}
    entries.forEach(([id], index) => {
      map[id] = index + 1
    })
    return map
  }, [layout])
  const askedFrom = useMemo(() => {
    const used = Object.values(numbers)
    return used.length ? Math.max(...used) : 0
  }, [numbers])


  const active = mode === 'resolve' ? activeId : null
  const activeRow = active ? rows.find((row) => row.id === active) : null
  const activeIsOpen = activeRow ? ['unclear', 'missing'].includes(marks[activeRow.id]) : false
  const lifted = mode === 'resolve' && activeRow && activeIsOpen
  const liftedId = lifted ? active : null

  useEffect(() => {
    setAnswering(null)
    setDraft('')
  }, [mode])

  /* Notes sit in the two margins, level with the phrase they came from. A
     recorded run carries the y each note sat at; anything else is measured
     from the phrases, in reading order, so two notes never collide. */
  useLayoutEffect(() => {
    const area = areaRef.current
    if (!area) return undefined
    let frame = 0

    const measure = () => {
      const box = area.getBoundingClientRect()
      /* DeskFit scales the whole desk to the window, so a client rect is in
         scaled pixels while `top` and the rule coordinates are applied in CSS
         pixels. Without this the notes bunch towards the top of the letter on
         any window that is not exactly 1487 wide. */
      const k = area.offsetWidth ? box.width / area.offsetWidth : 1
      const width = area.offsetWidth || box.width
      const local = (value) => value / k
      const letterEl = area.querySelector('.letter-col')
      const letterRect = letterEl ? letterEl.getBoundingClientRect() : box
      const noteEls = Array.from(area.querySelectorAll('[data-note]'))
      if (!noteEls.length) {
        setLayout({ height: letterRect.height, notes: {}, lines: [] })
        setReady(true)
        return
      }

      const noteW = noteEls[0].offsetWidth
      const anchors = {}
      area.querySelectorAll('[data-phrase]').forEach((el) => {
        const id = el.getAttribute('data-phrase')
        if (anchors[id]) return
        const rects = Array.from(el.getClientRects()).filter((rect) => rect.width > 0)
        if (!rects.length) return
        const first = rects[0]
        const last = rects[rects.length - 1]
        anchors[id] = {
          left: local(first.left - box.left),
          right: local(last.right - box.left),
          firstY: local(first.top - box.top + first.height / 2),
          lastY: local(last.top - box.top + last.height / 2),
        }
      })

      const order = noteEls
        .map((el) => {
          const id = el.getAttribute('data-note')
          const row = rows.find((item) => item.id === id)
          const anchor = anchors[id] || null
          return {
            id,
            row,
            anchor,
            height: el.offsetHeight,
            anchorY: anchor ? anchor.firstY : null,
          }
        })
        .sort((a, b) => (a.anchorY ?? 9999) - (b.anchorY ?? 9999))

      const cursor = { left: -1000, right: -1000 }
      const placed = {}
      const lines = []
      /* How far down the page the lowest note reaches. A short letter leaves
         the notes with nowhere to go, so the sheet has to grow past the letter
         instead of letting the notes spill over the tally. */
      let lowest = 0
      /* The letter's own content height, measured from its last paragraph.
         The area carries a min-height, so the column's own rect stretches with
         it and would feed the page height back into itself. */
      const paras = area.querySelectorAll('.letter-text p')
      const lastPara = paras.length ? paras[paras.length - 1] : null
      const askedEl = area.querySelector('.letter-asked')
      const contentBottom = Math.max(
        lastPara ? local(lastPara.getBoundingClientRect().bottom - box.top) : 0,
        askedEl ? local(askedEl.getBoundingClientRect().bottom - box.top) : 0,
      )
      const bottom = contentBottom || local(letterRect.height)

      order.forEach((item) => {
        const anchor = item.anchor
        /* Left when the phrase sits in the left half of the letter, right when
           it sits in the right half, so the rule between them stays short. */
        const preferred = item.row?.side || (anchor ? (anchor.left + anchor.right) / 2 < width / 2 ? 'left' : 'right' : 'left')
        const option = (side) => {
          /* A note sits level with its phrase, pushed clear of the note
             above it in the same margin. */
          const wanted = Math.max((item.anchorY ?? 0) - item.height / 2, 0)
          const y = Math.max(wanted, cursor[side] + 10)
          return { side, y, drift: y - wanted }
        }
        /* The lifted card is wider than a note, so it takes the next free
           place in the left margin and never sits on top of another note. */
        if (item.id === liftedId) {
          const y = Math.max((item.anchorY ?? 0) - item.height / 2, cursor.left + 10, 0)
          placed[item.id] = { side: 'left', y }
          /* The card renders 50px below the slot it was given (see cardY), so
             the column has to hold that offset too, or the card lands on the
             note underneath it. */
          cursor.left = y + item.height + CARD_DROP
          lowest = Math.max(lowest, y + item.height + CARD_DROP)
          if (anchor) {
            const endX = anchor.left - 7
            const startX = noteW - 26
            const startY = y + 54
            lines.push({
              id: item.id,
              points:
                endX - startX > 80
                  ? `${startX},${startY} ${endX - 62},${startY} ${endX},${anchor.firstY}`
                  : `${startX},${startY} ${endX},${anchor.firstY}`,
            })
          }
          return
        }

        const primary = option(preferred)
        const other = option(preferred === 'left' ? 'right' : 'left')
        const pick = primary.drift <= other.drift ? primary : other
        cursor[pick.side] = pick.y + item.height
        placed[item.id] = { side: pick.side, y: pick.y }
        lowest = Math.max(lowest, pick.y + item.height)

        if (!anchor) return
        /* The rule leaves the note's inner edge, runs out a little, then meets
           the phrase it belongs to: the start of it from the left margin, the
           end of it from the right. */
        const startX = pick.side === 'left' ? noteW - 26 : width - noteW - 4
        const startY = pick.y + 54
        const endX = pick.side === 'left' ? anchor.left - 7 : anchor.right + 7
        const endY = pick.side === 'left' ? anchor.firstY : anchor.lastY
        const reach = pick.side === 'left' ? endX - startX : startX - endX
        const points =
          reach > 80
            ? `${startX},${startY} ${pick.side === 'left' ? endX - 62 : endX + 62},${startY} ${endX},${endY}`
            : `${startX},${startY} ${endX},${endY}`
        lines.push({ id: item.id, points })
      })

      const liftedItem = liftedId ? order.find((item) => item.id === liftedId) : null
      /* The page is as tall as the tallest thing on it: the letter, the lowest
         note, or the lifted card. A short letter used to leave the notes
         running into the tally, which is what broke on a five line request. */
      const liftedBottom =
        liftedItem && placed[liftedId] ? placed[liftedId].y + liftedItem.height + 20 : 0
      const pageHeight = Math.min(
        Math.max(bottom, lowest + 26, liftedBottom, MIN_PAGE_HEIGHT),
        MAX_PAGE_HEIGHT,
      )

      /* Spare room on a short letter is shared out between the notes, so the
         margins read as a full page of notes rather than a stack at the top. */
      const ids = order.map((item) => item.id)
      if (ids.length > 1 && lowest > 0) {
        const gapExtra = Math.max(0, (pageHeight - 26 - lowest) / (ids.length - 1))
        if (gapExtra > 0.5) {
          ids.forEach((id, index) => {
            if (placed[id]) placed[id] = { ...placed[id], y: placed[id].y + index * gapExtra }
          })
        }
      }

      setLayout({
        height: pageHeight,
        notes: placed,
        lines,
        noteW,
        cardHeight: liftedItem ? liftedItem.height : 0,
      })
      setReady(true)
    }

    const schedule = () => {
      window.cancelAnimationFrame(frame)
      frame = window.requestAnimationFrame(measure)
    }
    schedule()
    const observer = new ResizeObserver(schedule)
    observer.observe(area)
    window.addEventListener('resize', schedule)
    if (document.fonts?.ready) document.fonts.ready.then(schedule).catch(() => {})
    /* The card opens with a width transition, so the height read in the first
       frame is the closed note's. Measure again once it has settled, or the
       card sits on top of the note below it. */
    const settle = liftedId ? window.setTimeout(schedule, 260) : 0
    return () => {
      window.cancelAnimationFrame(frame)
      observer.disconnect()
      window.removeEventListener('resize', schedule)
      if (settle) window.clearTimeout(settle)
    }
  }, [noteRows.length, visibleNotes.length, showAllNotes, showAllAsked, mode, active, liftedId, edits, sourceText, rows])

  function commit(id) {
    const value = draft.trim()
    if (!value) return
    onEdit(id, value)
    setAnswering(null)
    setDraft('')
    const next = rows.find((row) => row.id !== id && ['unclear', 'missing'].includes(marks[row.id]))
    if (next) setActiveId(next.id)
  }

  function acceptDefault(row) {
    onEdit(row.id, row.default)
    const next = rows.find((item) => item.id !== row.id && ['unclear', 'missing'].includes(marks[item.id]))
    if (next) setActiveId(next.id)
  }

  function valueOf(row) {
    return answerOf(row, edits[row.id], marks[row.id])
  }

  function pickRow(id) {
    if (mode === 'annotate') {
      setActiveId(id)
      onGo('resolve')
      return
    }
    setActiveId(id)
    setAnswering(null)
    setDraft('')
  }

  const cardTop = activeRow ? layout.notes[activeRow.id]?.y : null
  /* The card hangs over the letter, the way the reference sheet has it, but it
     never runs past the last line: if there is not room below its note it
     slides up until it fits. */
  const cardY =
    cardTop == null
      ? 0
      : Math.max(0, Math.min(cardTop + CARD_DROP, (layout.height || 0) - (layout.cardHeight || 0) - 10))

  return (
    <section className={`stage stage-${mode}`}>
      <div className="sheet letter-sheet">
        <InkDefs />
        <Texture />
        <div className="sheet-head">
          <h1 className="sheet-label">The client's message</h1>
          <span className="sheet-rule" aria-hidden="true" />
        </div>

        <div className="letter-area" ref={areaRef} style={{ minHeight: layout.height || undefined }}>
          <div className="letter-col">
            <div className={`letter-text${ready ? ' is-ready' : ''}`}>
              {paragraphs.map((para, pi) => (
                <p className={`letter-p${pi === 0 ? ' is-first' : ''}`} key={`para-${pi}`}>
                  {para.map((segment, index) =>
                    segment.id ? (
                      <mark
                        key={`${segment.id}-${index}`}
                        className={`letter-span${segment.underline ? '' : ' is-anchor'}${
                          active === segment.id ? ' is-lit' : ''
                        }`}
                        data-phrase={segment.id}
                        style={{ '--tint': tintOf(segment.id) }}
                        onClick={() => pickRow(segment.id)}
                      >
                        {segment.text}
                      </mark>
                    ) : (
                      <span key={`plain-${index}`}>{segment.text}</span>
                    ),
                  )}
                </p>
              ))}

              {notMentioned.length ? (
                <div className={`letter-asked${ready ? ' is-ready' : ''}`}>
                  <div className="asked-head">
                    <span className="asked-title">Still to ask</span>
                    <span className="asked-sub">
                      {notMentioned.length} decisions the message never mentions
                    </span>
                  </div>
                  <ol className="asked-list" start={askedFrom + 1}>
                    {(showAllAsked ? notMentioned : notMentioned.slice(0, 12)).map((row, index) => (
                      <li key={row.id}>
                        <span className="asked-n">{askedFrom + index + 1}</span>
                        <span className="asked-name">{labelOf(row)}</span>
                        <span className="asked-lead" aria-hidden="true" />
                      </li>
                    ))}
                    {!showAllAsked && notMentioned.length > 12 ? (
                      <li className="asked-more">
                        <button
                          type="button"
                          className="asked-more-btn"
                          onClick={() => setShowAllAsked(true)}
                        >
                          <span className="asked-n">…</span>
                          <span className="asked-name">{notMentioned.length - 12} more</span>
                          <span className="asked-lead" aria-hidden="true" />
                        </button>
                      </li>
                    ) : null}
                  </ol>
                </div>
              ) : null}
            </div>
          </div>



          {visibleNotes.map((row) => {
            const mark = marks[row.id]
            const place = layout.notes[row.id]
            const style = place ? { top: place.y } : { top: 0, visibility: 'hidden' }
            const isLifted = lifted && active === row.id

            if (isLifted) {
              return (
                <aside
                  key={row.id}
                  className={`budget-card${ready ? ' is-ready' : ''}`}
                  data-note={row.id}
                  /* The notes column narrows on smaller screens; the card has
                     to narrow with it or it runs into the letter. */
                  style={{ top: cardY, width: layout.noteW ? layout.noteW - 4 : undefined }}
                >
                  <div className="card-head">
                    <span className="mnote-n" style={{ '--tint': tintOf(row.id) }}>{numbers[row.id] || 1}</span>
                    <span className="card-flag">{labelOf(row)}</span>
                  </div>
                  <p className="card-q">{row.cardQuestion || row.question}</p>
                  {answering === row.id ? (
                    <form
                      className="card-form"
                      onSubmit={(event) => {
                        event.preventDefault()
                        commit(row.id)
                      }}
                    >
                      <input
                        autoFocus
                        value={draft}
                        onChange={(event) => setDraft(event.target.value)}
                        placeholder="Your answer"
                        aria-label={`Your answer for ${row.decision}`}
                      />
                      <div className="card-keys">
                        <button type="submit" className="key-dark">
                          Save
                        </button>
                        <button
                          type="button"
                          className="key-line"
                          onClick={() => {
                            setAnswering(null)
                            setDraft('')
                          }}
                        >
                          Cancel
                        </button>
                      </div>
                    </form>
                  ) : (
                    <>
                      <p className="card-answer">{valueOf(row) || draft || row.default}</p>
                      <div className="card-keys">
                        <button type="button" className="key-dark" onClick={() => acceptDefault(row)}>
                          Use default
                        </button>
                        <button type="button" className="key-line" onClick={() => setAnswering(row.id)}>
                          Write my own
                        </button>
                      </div>
                    </>
                  )}
                </aside>
              )
            }

            return (
              <aside
                key={row.id}
                className={`mnote${mode === 'annotate' ? ' is-chip' : ''}${ready ? ' is-ready' : ''}${active === row.id ? ' is-lit' : ''}`}
                data-note={row.id}
                data-side={place?.side || 'left'}
                data-mark={mark}
                style={style}
                onClick={() => pickRow(row.id)}
              >
                <div className="mnote-top">
                  <span className="mnote-n" style={{ '--tint': tintOf(row.id) }}>{numbers[row.id] || 1}</span>
                  <span className="mnote-label">{labelOf(row)}</span>
                  {mode === 'annotate' ? <span className="chip-mark" data-mark={mark} /> : null}
                </div>
                <p className="mnote-q">{mode === 'resolve' && row.questionResolve ? row.questionResolve : row.question}</p>
                {mode === 'resolve' ? (
                  <>
                    <Stamp mark={mark} name={authorName} />
                    <p className="mnote-answer">{valueOf(row) || row.default}</p>
                  </>
                ) : (
                  <Stamp mark={mark} name={authorName} />
                )}
              </aside>
            )
          })}

          {hiddenNotes > 0 ? (
            <button
              type="button"
              className="mnote-more"
              style={{ top: Math.max(0, (layout.height || 0) - 30) }}
              onClick={(event) => {
                event.stopPropagation()
                setShowAllNotes(true)
              }}
            >
              +{hiddenNotes} more not shown
            </button>
          ) : null}
        </div>

        <div className="sheet-foot">
          <Tally counts={counts} />
          <div className="foot-right">
            {mode === 'resolve' && counts.some((entry) => entry.key === 'assumed') ? (
              <label className="foot-sign">
                <span>assumed by</span>
                <input
                  value={authorName}
                  onChange={(event) => onAuthorChange(event.target.value)}
                  placeholder="your name"
                  aria-label="Your name, for anything you assumed"
                />
              </label>
            ) : null}
            <button type="button" className="key-primary" onClick={() => onGo(mode === 'resolve' ? 'send' : 'resolve')}>
              {mode === 'resolve' ? 'Continue to send' : 'Resolve open items'}
            </button>
          </div>
        </div>
        {mode === 'resolve' ? (
          <div className="foot-progress" aria-hidden="true">
            <span
              className="foot-progress-fill"
              style={{ width: `${Math.round((settled / Math.max(1, counts.reduce((sum, entry) => sum + entry.count, 0))) * 100)}%` }}
            />
          </div>
        ) : null}
      </div>

      {mode === 'resolve' && false ? (
        <div className="stage-links">
          <button type="button" className={`quiet-link${copyState === 'brief' ? ' is-done' : ''}`} onClick={() => onCopy('brief')}>
            {copyState === 'brief' ? 'brief copied' : 'copy the brief'}
          </button>
          <button
            type="button"
            className={`quiet-link${copyState === 'questions' ? ' is-done' : ''}`}
            onClick={() => onCopy('questions')}
          >
            {copyState === 'questions' ? 'questions copied' : 'copy the open questions'}
          </button>
        </div>
      ) : null}

      <Mascot station={mode} />
    </section>
  )
}

/* ------------------------------------------------- closing the loop */

/* Improvement 3 from the Round 2 document: the workflow used to stop one step
   short. The questions went out, the client answered in the same chat window,
   and the answers were retyped into the brief by hand. This block is the step
   that was missing. Paste the reply, and the same engine runs against it and
   merges into the run already on the page: a row the reply settles becomes
   Confirmed on the client's new words, a row it does not settle stays open and
   visibly so, and nothing that was already Confirmed is unsettled by a reply
   that simply does not mention it.

   The four lines below the field are only ever printed from what the merge
   returned. Nothing here is written by hand for the demo. */
function ReturnedBlock({ run, onMerge, mergeBusy, mergeError }) {
  const [reply, setReply] = useState('')
  const changes = run?.changes || []
  const merged = Boolean(run?.reply_text)
  const settledByReply = run?.settled_by_reply || 0
  const stillOpen = run?.counts?.unsettled ?? 0

  if (merged) {
    return (
      <div className="returned-block">
        <p className="block-label">After the reply</p>
        <ul className="returned-rows">
          <li className="returned-row">
            <span className="returned-k">Replied</span>
            <span className="returned-v">
              <q className="returned-q">{run.reply_text.length > 140 ? `${run.reply_text.slice(0, 140).trim()}…` : run.reply_text}</q>
            </span>
          </li>
          <li className="returned-row">
            <span className="returned-k">Settled</span>
            <span className="returned-v">
              {settledByReply === 0
                ? 'Nothing in this reply settled a decision on its own.'
                : `${settledByReply} of the ${changes.length} rows it moved ${settledByReply === 1 ? 'is' : 'are'} now Confirmed on the client's own words`}
            </span>
          </li>
          {changes.length ? (
            <li className="returned-row">
              <span className="returned-k">Moved</span>
              <span className="returned-v">
                {changes.map((change, index) => (
                  <span key={change.id} className="returned-move">
                    {index > 0 ? <span className="returned-sep" aria-hidden="true"> · </span> : null}
                    <span className="returned-move-id">{change.id}</span> {change.from} → {change.to}
                  </span>
                ))}
              </span>
            </li>
          ) : null}
          <li className={`returned-row${stillOpen ? ' is-open' : ''}`}>
            <span className="returned-k">Still open</span>
            <span className="returned-v">
              {stillOpen === 0
                ? 'Nothing. Every decision on the checklist is settled.'
                : `${stillOpen} ${stillOpen === 1 ? 'decision is' : 'decisions are'} still on the question list`}
            </span>
          </li>
        </ul>
      </div>
    )
  }

  return (
    <div className="returned-block">
      <p className="block-label">The client replied</p>
      <p className="returned-lead">
        Paste what they answered. The same checklist runs against their words, and anything they settle
        turns Confirmed with their sentence attached to it.
      </p>
      <textarea
        className="returned-field"
        value={reply}
        rows={2}
        spellCheck={false}
        placeholder="Paste the client's reply here."
        onChange={(event) => setReply(event.target.value)}
        aria-label="The client's reply"
      />
      <div className="returned-actions">
        <button
          type="button"
          className="btn btn-primary"
          disabled={!reply.trim() || mergeBusy || !onMerge}
          onClick={() => onMerge(reply)}
        >
          {mergeBusy ? 'Merging…' : 'Merge the reply'}
        </button>
        <span className="returned-hint">The questions above do not change. Only the answers do.</span>
      </div>
      {mergeError ? (
        <p className="returned-error" role="alert">
          {mergeError}
        </p>
      ) : null}
    </div>
  )
}

/* ---------------------------------------------------------------- station 04 */

function BriefSheet({ run, edits, sourceText, authorName, onGo, onCopy, copyState, onMerge, mergeBusy, mergeError, shareError, shared, onSaveBrief, saveNote }) {
  /* The brief is printed from the whole run, not from the rows the sheet chose
     to annotate, so its counts and the tally on the other two stations are the
     same numbers. */
  const rows = run.allRows || run.rows
  const marks = {}
  for (const row of rows) marks[row.id] = markOf(row, edits[row.id])

  const settled = rows.filter((row) => ['confirmed', 'assumed'].includes(marks[row.id]))
  const open = rows.filter((row) => ['unclear', 'missing'].includes(marks[row.id]))
  const unclearCount = rows.filter((row) => marks[row.id] === 'unclear').length
  const missingCount = rows.filter((row) => marks[row.id] === 'missing').length
  const [guardOverride, setGuardOverride] = useState(false)
  useEffect(() => {
    setGuardOverride(false)
  }, [run, open.length])
  const isGuardBlocked = open.length > 0 && !guardOverride
  const budget = rows.find((row) => /budget/i.test(row.decision))
  const listed = settled.filter((row) => row !== budget)

  function valueOf(row) {
    return answerOf(row, edits[row.id], marks[row.id])
  }

  const headline = run.headline || `${run.checklist?.label || 'Project'} brief`
  const confirmedCount = settled.length

  const slipText = buildSlip(run, listed, budget, valueOf)
  const mailLinks = mailtoLinks(open, marks)
  const slipMax = 1600
  const slipCount = slipText.length

  return (
    <section className="stage stage-send">
      <div className="sheet brief-sheet">
        <InkDefs />
        <Texture />
        <div className="sheet-head">
          <span className="sheet-label">The brief</span>
          <span className="sheet-rule" aria-hidden="true" />
        </div>

        {shared ? (
          <p className="brief-shared">
            Opened from a shared link. The brief travelled inside the link and was stored nowhere.
          </p>
        ) : null}

        <h1 className="brief-headline">{headline}</h1>

        <ReturnedBlock
          run={run}
          onMerge={onMerge}
          mergeBusy={mergeBusy}
          mergeError={mergeError}
        />

        <div className="brief-block">
          <p className="block-label">Confirmed decisions ({confirmedCount})</p>
          <ul className="brief-rows">
            {listed.map((row, index) => (
              <li className="brief-row" key={row.id}>
                <span className="mnote-n">{index + 1}</span>
                <span className="brief-row-label">{labelOf(row)}</span>
                <span className="brief-divider" aria-hidden="true" />
                <span className="brief-row-value">{valueOf(row)}</span>
                <Stamp mark={marks[row.id]} name={authorName} />
              </li>
            ))}
          </ul>
        </div>

        <div className="brief-block">
          <p className="block-label">Not said ({open.length})</p>
          <p className="brief-notsaid">
            {open.map((row, index) => (
              <span className="ns-item" key={row.id}>
                {index > 0 ? <span className="ns-gap" aria-hidden="true" /> : null}
                {index + 1}) {row.decision}
                {/* On paper the default travels with its question: the printed
                    brief is what goes into the call, and a question without the
                    answer we would propose is only half the sheet. On screen the
                    list stays the one line it always was. */}
                <span className="ns-default">default: {row.default}</span>
              </span>
            ))}
          </p>
        </div>

        {budget ? (
          <div className="brief-row brief-row-budget">
            <span className="brief-pad" aria-hidden="true" />
            <span className="brief-row-label">{labelOf(budget)}</span>
            <span className="brief-divider" aria-hidden="true" />
            <span className="brief-row-value">{valueOf(budget)}</span>
            <Stamp mark={marks[budget.id]} name={authorName} />
          </div>
        ) : null}

      </div>


      {open.length > 0 ? (
        <div
          className={`scope-guard${guardOverride ? ' is-overridden' : ''}`}
          role="status"
          aria-live="polite"
        >
          {isGuardBlocked ? (
            <>
              <p className="scope-guard-text">
                <strong>Quote blocked:</strong>{' '}
                {unclearCount} unclear, {missingCount} missing. Resolve open decisions or send the questions first.
              </p>
              <button
                type="button"
                className="scope-guard-override"
                onClick={() => setGuardOverride(true)}
              >
                Override &amp; quote anyway
              </button>
            </>
          ) : (
            <p className="scope-guard-text">
              <strong>Override active:</strong> quoting with {open.length} open{' '}
              {open.length === 1 ? 'item' : 'items'} left on the checklist.
            </p>
          )}
        </div>
      ) : null}

      <div className="slip">
        <div className="perforation" aria-hidden="true" />
        <div className="slip-main">
          <span className="slip-badge">Copy slip</span>
          {isGuardBlocked ? (
            <p className="slip-text slip-text--waiting">
              Waiting for the open decisions to be resolved.
            </p>
          ) : (
            <p className="slip-text">{slipText}</p>
          )}
        </div>
        <div className="slip-side">
          <div className="slip-keys">
            {mailLinks.map((href, index) => (
              <a
                className={`slip-key${
                  mailLinks.length === 1 ||
                  (mailLinks.length % 2 === 1 && index === mailLinks.length - 1)
                    ? ' slip-key--wide'
                    : ''
                }`}
                key={href}
                href={href}
              >
                {mailLinks.length === 1
                  ? 'Email these to the client'
                  : `Email ${index + 1} of ${mailLinks.length}`}
              </a>
            ))}
            <button
              type="button"
              className="slip-key slip-key--wide"
              onClick={() => onSaveBrief({ confirmed: confirmedCount, open: open.length })}
            >
              Save to history
            </button>
            <button
              type="button"
              className="slip-key slip-key--wide"
              disabled={isGuardBlocked}
              onClick={() => window.print()}
            >
              Print or save as PDF
            </button>
            <button
              type="button"
              className={`slip-key${copyState === 'slip' ? ' is-done' : ''}`}
              disabled={isGuardBlocked}
              onClick={() => onCopy('slip', slipText)}
            >
              {copyState === 'slip' ? 'Copied' : 'Copy'}
            </button>
            <button
              type="button"
              className={`slip-key${copyState === 'link' ? ' is-done' : ''}`}
              disabled={isGuardBlocked}
              onClick={() => onCopy('link')}
            >
              {copyState === 'link' ? 'Link copied' : 'Copy link'}
            </button>
          </div>
          {mailLinks.length > 1 ? (
            <p className="slip-note">
              The questions go out in {mailLinks.length} emails so no mail client cuts one short.
            </p>
          ) : null}
          {!isGuardBlocked ? (
            <p className="slip-count">
              {slipCount.toLocaleString('en-GB')} / {slipMax.toLocaleString('en-GB')} characters
            </p>
          ) : null}
          {saveNote ? <p className="slip-note">{saveNote}</p> : null}
          {shareError ? <p className="slip-error">{shareError}</p> : null}
        </div>
        <span className="slip-tear" aria-hidden="true">
          <Tear />
        </span>
      </div>

      <Mascot station="send" />
    </section>
  )
}

function buildSlip(run, listed, budget, valueOf) {
  const parts = [String(run.checklist?.label || 'project').toUpperCase(), 'NEW BUILD']
  for (const row of listed) {
    const value = valueOf(row)
    if (value) parts.push(`${labelOf(row)}: ${value.replace(/[“”]/g, '')}`)
  }
  if (budget && valueOf(budget)) parts.push(`${labelOf(budget)}: ${valueOf(budget).replace(/[“”]/g, '')}`)
  return parts.join(' · ')
}

/* ------------------------------------------------------- paper and ink texture */

const TEAR_W = 1150
const TEAR_H = 52

// traced from his reference photo: the paper edge wanders 0-28px, and the
// shadow band follows the same line 12px below it
const TEAR_EDGE = 'M0 28 L4 27 L12 26 L16 27 L20 26 L24 25 L28 26 L32 27 L36 28 L40 29 L44 30 L52 29 L60 30 L68 27 L84 28 L88 26 L91 25 L103 24 L107 22 L115 21 L119 22 L123 23 L127 25 L131 26 L139 27 L143 28 L151 30 L155 33 L159 32 L167 34 L171 35 L175 36 L179 37 L183 35 L187 34 L191 35 L195 34 L199 33 L203 32 L207 33 L211 35 L215 37 L223 38 L227 39 L231 40 L235 39 L238 37 L242 38 L250 36 L254 34 L262 33 L266 35 L270 36 L282 35 L286 34 L290 35 L298 36 L306 34 L310 33 L314 34 L330 33 L334 32 L338 31 L346 30 L350 27 L354 28 L358 27 L362 28 L366 30 L374 31 L382 30 L386 31 L390 30 L394 28 L402 29 L406 30 L410 32 L414 31 L418 33 L421 32 L429 31 L437 32 L441 33 L445 36 L449 35 L453 37 L457 38 L461 39 L465 38 L469 37 L473 38 L477 39 L489 38 L493 35 L497 34 L501 35 L513 34 L517 33 L521 31 L529 32 L533 30 L537 29 L541 27 L545 26 L557 25 L561 26 L565 24 L568 23 L576 21 L580 22 L584 21 L588 22 L592 24 L596 25 L608 23 L616 25 L620 26 L624 25 L632 24 L636 23 L640 25 L652 24 L656 23 L660 24 L668 23 L672 21 L676 22 L680 23 L684 24 L688 25 L692 27 L696 28 L704 27 L712 28 L716 31 L724 30 L744 29 L748 27 L751 26 L755 27 L767 26 L775 24 L779 23 L783 24 L791 26 L795 28 L799 27 L803 28 L807 30 L815 29 L823 31 L827 32 L831 31 L835 29 L839 28 L843 29 L847 28 L851 27 L859 25 L863 24 L867 23 L871 21 L875 20 L879 21 L887 20 L891 19 L895 17 L898 19 L902 18 L906 20 L910 19 L918 18 L922 16 L930 17 L934 18 L942 20 L946 18 L950 19 L958 18 L962 17 L974 19 L978 21 L982 22 L986 23 L990 25 L1002 24 L1006 26 L1014 27 L1022 28 L1026 29 L1030 27 L1034 26 L1046 25 L1050 24 L1054 21 L1062 19 L1066 20 L1077 21 L1089 19 L1093 20 L1097 19 L1101 18 L1105 15 L1109 16 L1113 13 L1125 14 L1133 13 L1145 12 L1150 12'
const TEAR_BAND = 'M0 28 L4 27 L12 26 L16 27 L20 26 L24 25 L28 26 L32 27 L36 28 L40 29 L44 30 L52 29 L60 30 L68 27 L84 28 L88 26 L91 25 L103 24 L107 22 L115 21 L119 22 L123 23 L127 25 L131 26 L139 27 L143 28 L151 30 L155 33 L159 32 L167 34 L171 35 L175 36 L179 37 L183 35 L187 34 L191 35 L195 34 L199 33 L203 32 L207 33 L211 35 L215 37 L223 38 L227 39 L231 40 L235 39 L238 37 L242 38 L250 36 L254 34 L262 33 L266 35 L270 36 L282 35 L286 34 L290 35 L298 36 L306 34 L310 33 L314 34 L330 33 L334 32 L338 31 L346 30 L350 27 L354 28 L358 27 L362 28 L366 30 L374 31 L382 30 L386 31 L390 30 L394 28 L402 29 L406 30 L410 32 L414 31 L418 33 L421 32 L429 31 L437 32 L441 33 L445 36 L449 35 L453 37 L457 38 L461 39 L465 38 L469 37 L473 38 L477 39 L489 38 L493 35 L497 34 L501 35 L513 34 L517 33 L521 31 L529 32 L533 30 L537 29 L541 27 L545 26 L557 25 L561 26 L565 24 L568 23 L576 21 L580 22 L584 21 L588 22 L592 24 L596 25 L608 23 L616 25 L620 26 L624 25 L632 24 L636 23 L640 25 L652 24 L656 23 L660 24 L668 23 L672 21 L676 22 L680 23 L684 24 L688 25 L692 27 L696 28 L704 27 L712 28 L716 31 L724 30 L744 29 L748 27 L751 26 L755 27 L767 26 L775 24 L779 23 L783 24 L791 26 L795 28 L799 27 L803 28 L807 30 L815 29 L823 31 L827 32 L831 31 L835 29 L839 28 L843 29 L847 28 L851 27 L859 25 L863 24 L867 23 L871 21 L875 20 L879 21 L887 20 L891 19 L895 17 L898 19 L902 18 L906 20 L910 19 L918 18 L922 16 L930 17 L934 18 L942 20 L946 18 L950 19 L958 18 L962 17 L974 19 L978 21 L982 22 L986 23 L990 25 L1002 24 L1006 26 L1014 27 L1022 28 L1026 29 L1030 27 L1034 26 L1046 25 L1050 24 L1054 21 L1062 19 L1066 20 L1077 21 L1089 19 L1093 20 L1097 19 L1101 18 L1105 15 L1109 16 L1113 13 L1125 14 L1133 13 L1145 12 L1150 12 L1150 24 L1145 24 L1133 25 L1125 26 L1113 25 L1109 28 L1105 27 L1101 30 L1097 31 L1093 32 L1089 31 L1077 33 L1066 32 L1062 31 L1054 33 L1050 36 L1046 37 L1034 38 L1030 39 L1026 41 L1022 40 L1014 39 L1006 38 L1002 36 L990 37 L986 35 L982 34 L978 33 L974 31 L962 29 L958 30 L950 31 L946 30 L942 32 L934 30 L930 29 L922 28 L918 30 L910 31 L906 32 L902 30 L898 31 L895 29 L891 31 L887 32 L879 33 L875 32 L871 33 L867 35 L863 36 L859 37 L851 39 L847 40 L843 41 L839 40 L835 41 L831 43 L827 44 L823 43 L815 41 L807 42 L803 40 L799 39 L795 40 L791 38 L783 36 L779 35 L775 36 L767 38 L755 39 L751 38 L748 39 L744 41 L724 42 L716 43 L712 40 L704 39 L696 40 L692 39 L688 37 L684 36 L680 35 L676 34 L672 33 L668 35 L660 36 L656 35 L652 36 L640 37 L636 35 L632 36 L624 37 L620 38 L616 37 L608 35 L596 37 L592 36 L588 34 L584 33 L580 34 L576 33 L568 35 L565 36 L561 38 L557 37 L545 38 L541 39 L537 41 L533 42 L529 44 L521 43 L517 45 L513 46 L501 47 L497 46 L493 47 L489 50 L477 51 L473 50 L469 49 L465 50 L461 51 L457 50 L453 49 L449 47 L445 48 L441 45 L437 44 L429 43 L421 44 L418 45 L414 43 L410 44 L406 42 L402 41 L394 40 L390 42 L386 43 L382 42 L374 43 L366 42 L362 40 L358 39 L354 40 L350 39 L346 42 L338 43 L334 44 L330 45 L314 46 L310 45 L306 46 L298 48 L290 47 L286 46 L282 47 L270 48 L266 47 L262 45 L254 46 L250 48 L242 50 L238 49 L235 51 L231 52 L227 51 L223 50 L215 49 L211 47 L207 45 L203 44 L199 45 L195 46 L191 47 L187 46 L183 47 L179 49 L175 48 L171 47 L167 46 L159 44 L155 45 L151 42 L143 40 L139 39 L131 38 L127 37 L123 35 L119 34 L115 33 L107 34 L103 36 L91 37 L88 38 L84 40 L68 39 L60 42 L52 41 L44 42 L40 41 L36 40 L32 39 L28 38 L24 37 L20 38 L16 39 L12 38 L4 39 L0 40 Z'
const TEAR_GREEN = 'M0 40 L4 39 L12 38 L16 39 L20 38 L24 37 L28 38 L32 39 L36 40 L40 41 L44 42 L52 41 L60 42 L68 39 L84 40 L88 38 L91 37 L103 36 L107 34 L115 33 L119 34 L123 35 L127 37 L131 38 L139 39 L143 40 L151 42 L155 45 L159 44 L167 46 L171 47 L175 48 L179 49 L183 47 L187 46 L191 47 L195 46 L199 45 L203 44 L207 45 L211 47 L215 49 L223 50 L227 51 L231 52 L235 51 L238 49 L242 50 L250 48 L254 46 L262 45 L266 47 L270 48 L282 47 L286 46 L290 47 L298 48 L306 46 L310 45 L314 46 L330 45 L334 44 L338 43 L346 42 L350 39 L354 40 L358 39 L362 40 L366 42 L374 43 L382 42 L386 43 L390 42 L394 40 L402 41 L406 42 L410 44 L414 43 L418 45 L421 44 L429 43 L437 44 L441 45 L445 48 L449 47 L453 49 L457 50 L461 51 L465 50 L469 49 L473 50 L477 51 L489 50 L493 47 L497 46 L501 47 L513 46 L517 45 L521 43 L529 44 L533 42 L537 41 L541 39 L545 38 L557 37 L561 38 L565 36 L568 35 L576 33 L580 34 L584 33 L588 34 L592 36 L596 37 L608 35 L616 37 L620 38 L624 37 L632 36 L636 35 L640 37 L652 36 L656 35 L660 36 L668 35 L672 33 L676 34 L680 35 L684 36 L688 37 L692 39 L696 40 L704 39 L712 40 L716 43 L724 42 L744 41 L748 39 L751 38 L755 39 L767 38 L775 36 L779 35 L783 36 L791 38 L795 40 L799 39 L803 40 L807 42 L815 41 L823 43 L827 44 L831 43 L835 41 L839 40 L843 41 L847 40 L851 39 L859 37 L863 36 L867 35 L871 33 L875 32 L879 33 L887 32 L891 31 L895 29 L898 31 L902 30 L906 32 L910 31 L918 30 L922 28 L930 29 L934 30 L942 32 L946 30 L950 31 L958 30 L962 29 L974 31 L978 33 L982 34 L986 35 L990 37 L1002 36 L1006 38 L1014 39 L1022 40 L1026 41 L1030 39 L1034 38 L1046 37 L1050 36 L1054 33 L1062 31 L1066 32 L1077 33 L1089 31 L1093 32 L1097 31 L1101 30 L1105 27 L1109 28 L1113 25 L1125 26 L1133 25 L1145 24 L1150 24 L1150 52 L0 52 Z'

function Texture() {
  return (
    <>
      <span className="grain" aria-hidden="true" />
      <span className="mottle" aria-hidden="true" />
      <span className="paper-edge" aria-hidden="true" />
    </>
  )
}

function Tear() {
  return (
    <svg className="tear" viewBox={`0 0 ${TEAR_W} ${TEAR_H}`} preserveAspectRatio="none" aria-hidden="true" focusable="false">
      <path d={TEAR_GREEN} style={{ fill: 'var(--desk)' }} />
      <path d={TEAR_BAND} fill="#062013" />
    </svg>
  )
}

function InkDefs() {
  return (
    <svg className="ink-defs" aria-hidden="true" focusable="false">
      <defs>
        <filter id="ink-wobble" x="-8%" y="-8%" width="116%" height="116%" colorInterpolationFilters="sRGB">
          <feTurbulence type="fractalNoise" baseFrequency="0.026 0.038" numOctaves="3" seed="7" result="noise" />
          <feDisplacementMap in="SourceGraphic" in2="noise" scale="1.8" xChannelSelector="R" yChannelSelector="G" />
        </filter>
        <filter id="ink-wobble-soft" x="-8%" y="-8%" width="116%" height="116%" colorInterpolationFilters="sRGB">
          <feTurbulence type="fractalNoise" baseFrequency="0.03 0.045" numOctaves="2" seed="19" result="noise" />
          <feDisplacementMap in="SourceGraphic" in2="noise" scale="1.1" xChannelSelector="R" yChannelSelector="G" />
        </filter>
      </defs>
    </svg>
  )
}

/* ------------------------------------------------------------------ the desk */

async function copyRich(html, text) {
  try {
    if (navigator.clipboard && window.ClipboardItem) {
      const item = new ClipboardItem({
        'text/html': new Blob([html], { type: 'text/html' }),
        'text/plain': new Blob([text], { type: 'text/plain' }),
      })
      await navigator.clipboard.write([item])
      return true
    }
  } catch {
    /* fall through to the plain path */
  }
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    const area = document.createElement('textarea')
    area.value = text
    document.body.appendChild(area)
    area.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(area)
    return ok
  }
}

function toHtml(text) {
  const body = text
    .split('\n')
    .map((line) => (line.trim() ? `<div>${line.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</div>` : '<div><br></div>'))
    .join('')
  return `<div style="font-family:Georgia,serif;font-size:15px;line-height:1.6">${body}</div>`
}

export default function Sheet({
  onCounts,
  stage,
  run,
  sourceText,
  edits,
  onEdit,
  onReset,
  text,
  onTextChange,
  projectType,
  onProjectTypeChange,
  checklists = [],
  maxChars = 8000,
  onCheck,
  onRecorded,
  busy,
  elapsed,
  error,
  suggested,
  kindChecking = false,
  picked,
  authorName,
  onAuthorChange,
  onGo,
  onRetry,
  onShareLink,
  shareError,
  onShareError,
  shared,
  onMerge,
  mergeBusy = false,
  mergeError = null,
  onOpenProfile,
  onSaveBrief,
  saveNote,
}) {
  const [activeId, setActiveId] = useState(null)
  const [copyState, setCopyState] = useState(null)
  const [signMissing, setSignMissing] = useState(false)
  const copyTimer = useRef(null)

  const rows = run?.rows || []
  const sections = run?.checklist?.sections || []
  const openRows = rows.filter((row) => ['unclear', 'missing'].includes(markOf(row, edits[row.id])))


  useEffect(() => {
    try {
      const saved = window.localStorage.getItem('briefready.draft')
      if (saved && !text) onTextChange(saved)
    } catch {
      /* storage can be blocked; the app works without it */
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    try {
      if (text) window.localStorage.setItem('briefready.draft', text)
    } catch {
      /* ignore */
    }
  }, [text])

  useEffect(() => {
    if (stage !== 'resolve' && stage !== 'annotate') return
    if (stage === 'resolve' && run?.demo?.active) {
      setActiveId(run.demo.active)
      return
    }
    const firstOpen = rows.find((row) => ['unclear', 'missing'].includes(markOf(row, edits[row.id])))
    setActiveId(firstOpen ? firstOpen.id : null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stage, run])

  const assumedCount = rows.filter((row) => markOf(row, edits[row.id]) === 'assumed').length

  function needsSignature() {
    if (assumedCount === 0 || authorName.trim()) return false
    setSignMissing(true)
    const field = document.querySelector('.foot-sign input')
    if (field) {
      field.scrollIntoView({ behavior: 'smooth', block: 'center' })
      field.focus()
    }
    return true
  }

  async function handleCopy(kind, payload) {
    if (needsSignature()) return
    if (kind === 'brief') {
      const brief = briefText({ run, edits, authorName })
      const ok = await copyRich(toHtml(brief), brief)
      if (!ok) return
    } else if (kind === 'questions') {
      const questions = openRows.map((row, index) => `${String(index + 1).padStart(2, '0')}. ${row.question}`).join('\n')
      const ok = await copyRich(toHtml(questions), questions)
      if (!ok) return
    } else if (kind === 'link') {
      const result = await onShareLink()
      if (!result || result.error) {
        onShareError(result?.error || 'The link could not be built.')
        return
      }
      onShareError(null)
      const ok = await copyRich(result.url, result.url)
      if (!ok) return
    } else {
      const ok = await copyRich(toHtml(payload), payload)
      if (!ok) return
    }
    setCopyState(kind)
    window.clearTimeout(copyTimer.current)
    copyTimer.current = window.setTimeout(() => setCopyState(null), 2400)
  }

  function goTo(target) {
    if (target === 'send' && needsSignature()) return
    onGo(target)
  }

  const reachable = run ? ['paste', 'annotate', 'resolve', 'send'] : ['paste']

  return (
    <div className="desk">
      <a className="desk-skip" href="#desk-main">
        Skip to the sheet
      </a>

      <header className="desk-bar">
        <div className="bar-top">
          <a className="desk-brand" href="/">
            <span className="desk-word">BriefReady</span>
            <span className="desk-tag">the questions a client request never answered</span>
          </a>
        </div>
        <Stations
          stage={stage}
          reachable={reachable}
          onGo={goTo}
          onOpenProfile={onOpenProfile}
        />
        {/* No account, no sign in. This is the name the brief already uses to
            sign anything you assumed, kept in this browser so you type it once.
            It is the only "profile" the product has, and it is real: it changes
            the stamps on the sheet. */}
        <div className="bar-sign">
          <span className="bar-sign-label">writing as</span>
          <input
            className="bar-sign-input"
            value={authorName}
            onChange={(event) => onAuthorChange(event.target.value)}
            placeholder="your name"
            aria-label="Your name, used on anything you assume"
            spellCheck={false}
          />
        </div>
      </header>

      <main className="desk-main" id="desk-main">
        {stage === 'paste' || !run ? (
          <Intake
            text={text}
            onTextChange={onTextChange}
            projectType={projectType}
            onProjectTypeChange={onProjectTypeChange}
            checklists={checklists}
            maxChars={maxChars}
            onCheck={onCheck}
            onRecorded={onRecorded}
            busy={busy}
            elapsed={elapsed}
            error={error}
            onRetry={onRetry}
            suggested={suggested}
            kindChecking={kindChecking}
            picked={picked}
            total={rows.length || checklists.find((entry) => entry.id === projectType)?.item_count || 20}
            sections={sections}
          />
        ) : null}

        {stage === 'annotate' && run ? (
          <LetterSheet
            run={run}
            sourceText={sourceText}
            edits={edits}
            mode="annotate"
            onCounts={onCounts}
            onEdit={onEdit}
            onReset={onReset}
            onGo={goTo}
            authorName={authorName}
            activeId={activeId}
            setActiveId={setActiveId}
            onCopy={handleCopy}
            copyState={copyState}
            onAuthorChange={onAuthorChange}
          />
        ) : null}

        {stage === 'resolve' && run ? (
          <LetterSheet
            run={run}
            sourceText={sourceText}
            edits={edits}
            mode="resolve"
            onCounts={onCounts}
            onEdit={onEdit}
            onReset={onReset}
            onGo={goTo}
            authorName={authorName}
            activeId={activeId}
            setActiveId={setActiveId}
            onCopy={handleCopy}
            copyState={copyState}
            onAuthorChange={onAuthorChange}
          />
        ) : null}

        {stage === 'send' && run ? (
          <BriefSheet
            run={run}
            edits={edits}
            sourceText={sourceText}
            authorName={authorName}
            onGo={goTo}
            onCopy={handleCopy}
            copyState={copyState}
            onMerge={onMerge}
            mergeBusy={mergeBusy}
            mergeError={mergeError}
            shareError={shareError}
            shared={shared}
            onSaveBrief={onSaveBrief}
            saveNote={saveNote}
          />
        ) : null}
      </main>
      {signMissing ? (
        <p className="desk-alert" role="alert">
          Put your name in the sheet first: anything assumed has to say who assumed it.
        </p>
      ) : null}
    </div>
  )
}
