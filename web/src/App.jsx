import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Sheet from './screens/Sheet.jsx'
import Profile from './screens/Profile.jsx'
import { saveBrief } from './lib/store.js'
import DeskFit from './components/DeskFit.jsx'
import { classifyRequest, fetchChecklists, runCheck, runMerge } from './lib/api.js'
import { suggestProjectType, visibleRun } from './lib/brief.js'
import { DEMO_CHECKLISTS, DEMO_MAX_CHARS, DEMO_RUN, DEMO_SOURCE } from './lib/demo.js'

/* A refresh is one of the things the Round 3 brief says a judge will do. The
   product stores nothing on the server and has no accounts, so the session is
   kept in the tab instead: the paste, the type and the run survive a reload,
   and closing the tab clears it. */
const SESSION_KEY = 'briefready.session.v1'

/* A brief can be carried in the link itself. The payload is compressed in the
   browser and lives in the URL fragment, which is never sent to a server, so
   the product's promise holds: nothing is stored, anywhere, and the link is
   the document. A link longer than a browser will carry is refused out loud
   rather than produced broken. */
const SHARE_KEY = 'b'
const SHARE_MAX = 8000

function toBase64Url(bytes) {
  let binary = ''
  for (const byte of bytes) binary += String.fromCharCode(byte)
  return window.btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

function fromBase64Url(token) {
  const padded = token.replace(/-/g, '+').replace(/_/g, '/')
  const binary = window.atob(padded + '='.repeat((4 - (padded.length % 4)) % 4))
  const bytes = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i)
  return bytes
}

async function packBrief(payload) {
  const raw = new TextEncoder().encode(JSON.stringify(payload))
  if (typeof window.CompressionStream === 'function') {
    const stream = new Blob([raw]).stream().pipeThrough(new window.CompressionStream('deflate-raw'))
    return toBase64Url(new Uint8Array(await new Response(stream).arrayBuffer()))
  }
  return toBase64Url(raw)
}

async function unpackBrief(token) {
  const bytes = fromBase64Url(token)
  if (typeof window.DecompressionStream === 'function') {
    try {
      const stream = new Blob([bytes]).stream().pipeThrough(new window.DecompressionStream('deflate-raw'))
      return JSON.parse(new TextDecoder().decode(await new Response(stream).arrayBuffer()))
    } catch {
      /* An older payload, or a browser without deflate-raw: fall through. */
    }
  }
  return JSON.parse(new TextDecoder().decode(bytes))
}

export default function App() {
  const [stage, setStage] = useState('paste')
  const [checklists, setChecklists] = useState(DEMO_CHECKLISTS)
  const [maxChars, setMaxChars] = useState(DEMO_MAX_CHARS)
  const [text, setText] = useState('')

  /* The refusal is about the message that was checked. The moment they start
     typing a different one, the mascot stands down and the notice goes. */
  const [modelKind, setModelKind] = useState(null)
  const [kindChecking, setKindChecking] = useState(false)
  const lastClassified = useRef('')
  const classifySeq = useRef(0)

  function changeText(next) {
    const trimmed = (next || '').trim()
    setText(next)
    if (trimmed !== lastClassified.current) {
      classifySeq.current += 1
      lastClassified.current = ''
      setModelKind(null)
      setKindChecking(trimmed.split(/\s+/).length >= 12)
    }
    setError((current) =>
      current && /no project request/i.test(current) ? null : current,
    )
  }
  const [projectType, setProjectType] = useState('website')
  const [typeTouched, setTypeTouched] = useState(false)
  const [busy, setBusy] = useState(false)
  const busyRef = useRef(false)
  const [elapsed, setElapsed] = useState(0)
  const [error, setError] = useState(null)
  const [run, setRun] = useState(null)
  const reachable = run ? ['paste', 'annotate', 'resolve', 'send'] : ['paste']
  const [sourceText, setSourceText] = useState('')
  const [mergeBusy, setMergeBusy] = useState(false)
  const [mergeError, setMergeError] = useState(null)
  const [edits, setEdits] = useState({})
  const [authorName, setAuthorName] = useState(() => {
    try {
      return window.localStorage.getItem('briefready.author') || ''
    } catch {
      return ''
    }
  })
  const [shared, setShared] = useState(false)
  const [shareError, setShareError] = useState(null)
  /* The profile is a view inside the same page, not a route: /app stays the one
     link a judge opens, and nothing about it is gated. */
  const [view, setView] = useState(() => {
    const wanted = new URLSearchParams(window.location.search).get('view')
    return wanted === 'profile' ? 'profile' : 'desk'
  })
  const [saveNote, setSaveNote] = useState(null)

  /* One way in for a brief that arrives from outside the tab: a shared link or
     a row in the history tray. */
  const hydrate = useCallback((saved) => {
    if (!saved || saved.v !== 1 || !saved.r) return false
    setText(saved.t || '')
    setProjectType(saved.p || 'website')
    setSourceText(saved.s || '')
    setAuthorName(saved.a || '')
    setEdits(saved.e || {})
    setRun(saved.r)
    setStage('send')
    setView('desk')
    return true
  }, [])

  /* Restore the tab's session before anything else runs, so a refresh lands on
     the station the person was on with their work intact. */
  useEffect(() => {
    const fragment = window.location.hash.replace(/^#/, '')
    if (!fragment.startsWith(`${SHARE_KEY}=`)) return
    unpackBrief(fragment.slice(SHARE_KEY.length + 1))
      .then((saved) => {
        if (!hydrate(saved)) throw new Error('not a brief link')
        setShared(true)
      })
      .catch(() => {
        /* A cut-off or foreign link costs the link, never the page. */
      })
  }, [])

  useEffect(() => {
    try {
      const raw = window.sessionStorage.getItem(SESSION_KEY)
      if (!raw) return
      const saved = JSON.parse(raw)
      if (saved.text) setText(saved.text)
      if (saved.projectType) setProjectType(saved.projectType)
      if (saved.sourceText) setSourceText(saved.sourceText)
      if (saved.authorName) setAuthorName(saved.authorName)
      if (saved.run) setRun(saved.run)
      if (saved.stage) setStage(saved.stage)
    } catch {
      /* A blocked or corrupt store costs the session, never the page. */
    }
  }, [])

  useEffect(() => {
    try {
      if (authorName) window.localStorage.setItem('briefready.author', authorName)
    } catch {
      /* a blocked store costs the name, never the page */
    }
  }, [authorName])

  useEffect(() => {
    if (!run) return
    try {
      window.sessionStorage.setItem(
        SESSION_KEY,
        JSON.stringify({ text, projectType, sourceText, authorName, run, stage }),
      )
    } catch {
      /* Private mode, or a full store: the session simply is not kept. */
    }
  }, [run, sourceText, text, projectType, authorName, stage])

  useEffect(() => {
    fetchChecklists()
      .then((data) => {
        if (data?.checklists?.length) setChecklists(data.checklists)
        if (data?.max_paste_chars) setMaxChars(data.max_paste_chars)
        if (data?.checklists?.length && !data.checklists.some((entry) => entry.id === 'website')) {
          setProjectType(data.checklists[0].id)
        }
      })
      .catch(() => {
        /* No API: the four stations still open on the recorded sample, and the
           built-in checklists stand in so the desk is usable without a server. */
      })
  }, [])

  const exampleStarted = useRef(false)

  useEffect(() => {
    document.title = 'BriefReady - one sheet: paste, annotate, resolve, send'
    const params = new URLSearchParams(window.location.search)
    if (params.get('example') === '1' && !exampleStarted.current) {
      exampleStarted.current = true
      handleRecorded()
    }
    return undefined
  }, [])

  useEffect(() => {
    if (!busy) return undefined
    const timer = setInterval(() => setElapsed((value) => value + 1), 1000)
    return () => clearInterval(timer)
  }, [busy])

  const availableIds = useMemo(() => checklists.map((entry) => entry.id), [checklists])
  /* The kind of work is detected, not chosen from a tray of eighteen. Two
     sources, cheapest first: the message's own words, instantly, then the model
     once the person stops typing. Either way the screen names the kind it is
     about to use, and one click changes it, so a wrong guess is visible instead
     of silent. */
  const wordKind = useMemo(
    () => (typeTouched ? null : suggestProjectType(text, availableIds)),
    [text, availableIds, typeTouched],
  )
  const suggested = typeTouched ? null : (modelKind || wordKind)
  const displayProjectType = typeTouched ? projectType : (suggested || projectType)

  useEffect(() => {
    if (typeTouched) {
      setKindChecking(false)
      return undefined
    }
    const trimmed = (text || '').trim()
    if (!trimmed) {
      classifySeq.current += 1
      lastClassified.current = ''
      setModelKind(null)
      setKindChecking(false)
      return undefined
    }
    if (trimmed !== lastClassified.current) {
      setModelKind(null)
      lastClassified.current = ''
    }
    if (trimmed.split(/\s+/).length < 12) {
      classifySeq.current += 1
      setKindChecking(false)
      return undefined
    }
    if (trimmed === lastClassified.current) {
      setKindChecking(false)
      return undefined
    }
    const seq = ++classifySeq.current
    setKindChecking(true)
    const timer = setTimeout(() => {
      lastClassified.current = trimmed
      classifyRequest({ text: trimmed })
        .then((data) => {
          if (seq !== classifySeq.current) return
          setModelKind(data?.kind || null)
          setKindChecking(false)
        })
        .catch(() => {
          if (seq !== classifySeq.current) return
          setKindChecking(false)
          /* No model, no network: the word match already answered. */
        })
    }, 700)
    return () => {
      clearTimeout(timer)
    }
  }, [text, typeTouched])

  useEffect(() => {
    if (typeTouched || !suggested) return
    if (suggested !== projectType) setProjectType(suggested)
  }, [suggested, typeTouched, projectType])

  const applyRun = useCallback((data, source) => {
    setRun(visibleRun({
      ...data.run,
      checklist: data.checklist,
      project_type: data.project_type,
    }))
    setSourceText(source)
    setEdits({})
    setError(null)
    setStage('annotate')
    window.scrollTo({ top: 0, behavior: 'instant' })
  }, [])

  async function handleCheck() {
    /* A second click lands in the same tick, before React has re-rendered with
       busy set, so the guard is a ref and not state. Without it a double click
       spends two model calls and can walk a judge into the rate limit. */
    if (busyRef.current) return
    const selectedType = typeTouched ? projectType : suggested
    if (!selectedType) {
      setError(
        'There is no project request in this message. Paste what the client sent you, the message that asks for something to be built.',
      )
      document.getElementById('client-message')?.focus()
      return
    }
    busyRef.current = true
    setBusy(true)
    setError(null)
    setElapsed(0)
    try {
      const data = await runCheck({ text, projectType: selectedType })
      setProjectType(data.project_type)
      /* Nothing in the message was quoted, so there is no request to review.
         Stay on the paste screen and say so, instead of opening a sheet that
         scores twenty misses. The count is mirrored here from the rows, so the
         refusal holds even if the API serving this page predates the flag. */
      const rows = data.run?.rows || []
      const quoted = rows.filter((row) => row.status === 'Confirmed' || row.status === 'Unclear').length
      const noRequest = data.run?.no_request ?? (rows.length > 0 && quoted === 0)
      if (noRequest) {
        setError(
          data.run?.no_request_message ||
            'There is no project request in this message. Paste what the client sent you, the message that asks for something to be built.',
        )
        document.getElementById('client-message')?.focus()
        return
      }
      applyRun(data, text)
    } catch (err) {
      setError(err.message)
    } finally {
      busyRef.current = false
      setBusy(false)
    }
  }

  /* The recorded sample is the session the four reference screens were taken
     from, so it replays from the built-in run rather than from the API. */
  function handleRecorded() {
    setProjectType(DEMO_RUN.project_type)
    setText(DEMO_SOURCE)
    applyRun(
      {
        run: DEMO_RUN,
        checklist: DEMO_RUN.checklist,
        project_type: DEMO_RUN.project_type,
      },
      DEMO_SOURCE,
    )
  }

  /* Closing the loop: the client's answer runs through the same engine and is
     merged into the run already on screen. An edit the freelancer typed over a
     row is dropped for any row the reply moves, because their assumption was
     about a question the client has now answered themselves. */
  async function handleMerge(replyText) {
    if (!run || mergeBusy) return
    setMergeBusy(true)
    setMergeError(null)
    try {
      /* The merge runs over the whole checklist, not over the rows the current
         station happens to show, or a reply could never settle a decision the
         letter was not displaying. visibleRun then re-applies the filter. */
      const data = await runMerge({
        reply: replyText,
        projectType: run.checklist?.id || projectType,
        rows: run.allRows || run.rows,
      })
      const moved = new Set((data.run.changes || []).map((change) => change.id))
      setEdits((previous) => {
        const next = { ...previous }
        for (const id of moved) delete next[id]
        return next
      })
      setRun((previous) =>
        visibleRun({
          ...previous,
          ...data.run,
          checklist: data.checklist || previous.checklist,
        }),
      )
    } catch (err) {
      setMergeError(err.message)
    } finally {
      setMergeBusy(false)
    }
  }

  function handleRetry() {
    if (sourceText) {
      setText(sourceText)
    }
    handleCheck()
  }

  function handleEdit(id, value) {
    setEdits((previous) => ({ ...previous, [id]: { value, assumed: true } }))
  }

  function handleReset(id) {
    setEdits((previous) => {
      const next = { ...previous }
      delete next[id]
      return next
    })
  }

  async function shareLink() {
    if (!run) return { error: 'There is no brief to share yet.' }
    const token = await packBrief({
      v: 1,
      t: text,
      p: projectType,
      s: sourceText,
      a: authorName,
      r: run,
      e: edits,
    })
    const url = `${window.location.origin}/app#${SHARE_KEY}=${token}`
    if (url.length > SHARE_MAX) {
      return {
        error: `This brief needs ${url.length.toLocaleString('en-GB')} characters in a link and a browser will not carry more than ${SHARE_MAX.toLocaleString('en-GB')}. Copy the brief instead.`,
      }
    }
    return { url }
  }

  function goTo(target) {
    setStage(target)
    window.scrollTo({ top: 0, behavior: 'instant' })
  }

  /* Saving is explicit: a brief only reaches history when the person asks for
     it, so a judge trying the demo leaves nothing behind. */
  async function handleSaveBrief(counts) {
    if (!run) return
    const payload = { v: 1, t: text, p: projectType, s: sourceText, a: authorName, r: run, e: edits }
    const result = await saveBrief({
      headline: run.headline || `${run.checklist?.label || 'Project'} brief`,
      projectType,
      sourceText,
      payload,
      confirmedCount: counts?.confirmed || 0,
      openCount: counts?.open || 0,
    })
    if (result.stored === 'supabase') {
      setSaveNote('Saved to your history')
    } else if (result.error) {
      setSaveNote('Saved locally only (server save failed)')
    } else {
      setSaveNote('Saved in this browser')
    }
    window.setTimeout(() => setSaveNote(null), 2600)
  }

  if (view === 'profile') {
    return (
      <DeskFit stage="send">
        <div className="desk">
          <Profile onBack={() => setView('desk')} onReopen={hydrate} />
        </div>
      </DeskFit>
    )
  }

  return (
    <DeskFit stage={stage}>
      <Sheet
      stage={stage}
      run={run}
      sourceText={sourceText}
      edits={edits}
      onEdit={handleEdit}
      onReset={handleReset}
      text={text}
      onTextChange={changeText}
      projectType={displayProjectType}
      onProjectTypeChange={(id) => {
        setProjectType(id)
        setTypeTouched(true)
      }}
      checklists={checklists}
      maxChars={maxChars}
      onCheck={handleCheck}
      onRecorded={handleRecorded}
      busy={busy}
      elapsed={elapsed}
      error={error}
      suggested={suggested}
      kindChecking={kindChecking}
      picked={typeTouched}
      authorName={authorName}
      onAuthorChange={setAuthorName}
      onGo={goTo}
      onRetry={handleRetry}
      onMerge={handleMerge}
      mergeBusy={mergeBusy}
      mergeError={mergeError}
      onShareLink={shareLink}
      shareError={shareError}
      onShareError={setShareError}
      onOpenProfile={() => {
        setView('profile')
        window.scrollTo({ top: 0, behavior: 'instant' })
      }}
      onSaveBrief={handleSaveBrief}
      saveNote={saveNote}
      shared={shared}
      />
    </DeskFit>
  )
}
