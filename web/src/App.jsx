import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Stepper from './components/Stepper.jsx'
import Paste from './screens/Paste.jsx'
import Review from './screens/Review.jsx'
import Brief from './screens/Brief.jsx'
import Questions from './screens/Questions.jsx'
import { fetchChecklists, runCheck, runRecorded } from './lib/api.js'
import { suggestProjectType } from './lib/brief.js'

export default function App() {
  const [step, setStep] = useState('paste')
  const [checklists, setChecklists] = useState([])
  const [maxChars, setMaxChars] = useState(8000)
  const [text, setText] = useState('')
  const [projectType, setProjectType] = useState('website')
  const [typeTouched, setTypeTouched] = useState(false)
  const [busy, setBusy] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const [error, setError] = useState(null)
  const [run, setRun] = useState(null)
  const [sourceText, setSourceText] = useState('')
  const [edits, setEdits] = useState({})
  const [authorName, setAuthorName] = useState('')
  const [loadError, setLoadError] = useState(null)

  useEffect(() => {
    fetchChecklists()
      .then((data) => {
        setChecklists(data.checklists)
        setMaxChars(data.max_paste_chars)
        if (data.checklists.length && !data.checklists.some((entry) => entry.id === 'website')) {
          setProjectType(data.checklists[0].id)
        }
      })
      .catch((err) => setLoadError(err.message))
  }, [])

  const exampleStarted = useRef(false)

  useEffect(() => {
    document.title = 'BriefReady - the tool: paste, review, brief, questions'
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
  const suggested = useMemo(
    () => (typeTouched ? null : suggestProjectType(text, availableIds)),
    [text, availableIds, typeTouched],
  )

  const applyRun = useCallback((data, source) => {
    setRun({
      ...data.run,
      checklist: data.checklist,
      project_type: data.project_type,
    })
    setSourceText(source)
    setEdits({})
    setError(null)
    setStep('review')
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }, [])

  async function handleCheck() {
    setBusy(true)
    setError(null)
    setElapsed(0)
    try {
      const data = await runCheck({ text, projectType })
      setProjectType(data.project_type)
      applyRun(data, text)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function handleRecorded() {
    setBusy(true)
    setError(null)
    setElapsed(0)
    try {
      const data = await runRecorded('website')
      setProjectType(data.project_type)
      setText(data.source_text)
      applyRun(data, data.source_text)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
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

  function goTo(target) {
    setStep(target)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const reachable = run ? ['paste', 'review', 'brief', 'questions'] : ['paste']

  return (
    <div className="app">
      <a className="skip-link" href="#main">
        Skip to the content
      </a>

      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <span className="brand-name">BriefReady</span>
            <span className="brand-rule" aria-hidden="true" />
            <span className="brand-tag">Round 2</span>
          </div>
          <Stepper step={step} reachable={reachable} onGo={goTo} />
        </div>
        <div className="topbar-rule" aria-hidden="true" />
      </header>

      <div id="main">
        {loadError ? (
          <div className="screen">
            <div className="note note-error" role="alert">
              <strong>The checklists did not load.</strong>
              <p>{loadError}</p>
              <p>
                The API is not answering. On a local run, start it with{' '}
                <code>uvicorn api.main:app --reload</code> and reload this page.
              </p>
            </div>
          </div>
        ) : null}

        {step === 'paste' ? (
          <Paste
            text={text}
            onTextChange={setText}
            projectType={projectType}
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
          />
        ) : null}

        {step === 'review' && run ? (
          <Review
            run={run}
            sourceText={sourceText}
            onBack={() => goTo('paste')}
            onNext={() => goTo('brief')}
            onRetry={handleRetry}
            busy={busy}
            elapsed={elapsed}
          />
        ) : null}

        {step === 'brief' && run ? (
          <Brief
            run={run}
            edits={edits}
            onEdit={handleEdit}
            onReset={handleReset}
            authorName={authorName}
            onAuthorChange={setAuthorName}
            onBack={() => goTo('review')}
            onNext={() => goTo('questions')}
          />
        ) : null}

        {step === 'questions' && run ? (
          <Questions run={run} onBack={() => goTo('brief')} />
        ) : null}
      </div>

      <footer className="site-foot">
        <p>BriefReady · CodeWarriors India 2026, Round 2 · built by Nitish Prabagaran</p>
        <p>No accounts. Nothing stored. No file uploads. No integrations.</p>
      </footer>
    </div>
  )
}
