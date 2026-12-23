const STEPS = [
  { id: 'paste', number: 1, label: 'Paste' },
  { id: 'review', number: 2, label: 'Review' },
  { id: 'brief', number: 3, label: 'Brief' },
  { id: 'questions', number: 4, label: 'Questions' },
]

export default function Stepper({ step, reachable, onGo }) {
  return (
    <nav className="stepper" aria-label="Steps">
      <ol>
        {STEPS.map((entry) => {
          const active = entry.id === step
          const enabled = reachable.includes(entry.id)
          return (
            <li key={entry.id}>
              <button
                type="button"
                className={`step ${active ? 'is-active' : ''}`}
                aria-current={active ? 'step' : undefined}
                aria-label={`Step ${entry.number}: ${entry.label}`}
                disabled={!enabled}
                onClick={() => enabled && onGo(entry.id)}
              >
                <span className="step-label">{entry.label}</span>
              </button>
            </li>
          )
        })}
      </ol>
    </nav>
  )
}
