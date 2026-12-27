import { useEffect, useMemo, useState } from 'react'
import {
  EMPTY_PROFILE,
  deleteBrief,
  listBriefs,
  loadProfile,
  readBrief,
  saveProfile,
  supabaseReady,
} from '../lib/store.js'

/* The writer's page. Not a dashboard with an avatar: a letterhead you sign, the
   terms you work on, and the tray of briefs you have already sent. Nothing here
   is gated and nothing is required; an empty profile still runs the four
   stations. */

const YOU = [
  ['full_name', 'Full name', 'signs anything you assumed'],
  ['role', 'Role', 'web designer, brand designer...'],
  ['studio', 'Studio or business', 'optional'],
  ['city', 'City', 'Chennai'],
  ['timezone', 'Timezone', 'Asia/Kolkata'],
  ['email', 'Email', 'you@studio.com'],
  ['phone', 'Phone or WhatsApp', ''],
  ['portfolio', 'Portfolio', 'yoursite.com'],
]

const TERMS = [
  ['currency', 'Currency', 'INR'],
  ['rate', 'Rate', 'hourly, day rate, or from X'],
  ['timeline', 'Typical timeline', '2 to 4 weeks'],
  ['payment_terms', 'Payment terms', '50% upfront, 50% on delivery'],
  ['revision_rounds', 'Revision rounds included', '2'],
  ['out_of_scope', 'Always out of scope', 'copywriting, photography, hosting'],
]

const DEFAULTS = [
  ['default_project_type', 'Usual kind of work', 'website'],
  ['email_tone', 'Email tone', 'short'],
]

function Field({ name, label, hint, value, onChange, type = 'text' }) {
  return (
    <label className="pf-field">
      <span className="pf-field-label">{label}</span>
      <input
        className="pf-field-input"
        type={type}
        value={value ?? ''}
        placeholder={hint}
        onChange={(event) => onChange(name, event.target.value)}
      />
    </label>
  )
}

export default function Profile({ onBack, onReopen }) {
  const [profile, setProfile] = useState(EMPTY_PROFILE)
  const [briefs, setBriefs] = useState([])
  const [loaded, setLoaded] = useState(false)
  const [saved, setSaved] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let live = true
    loadProfile().then((value) => {
      if (live) {
        setProfile(value)
        setLoaded(true)
      }
    })
    listBriefs().then((rows) => {
      if (live) setBriefs(rows)
    })
    return () => {
      live = false
    }
  }, [])

  const signature = profile.full_name.trim()
  const meta = useMemo(
    () => [profile.role, profile.city, profile.timezone].filter((part) => part && part.trim()),
    [profile.role, profile.city, profile.timezone],
  )

  function change(name, value) {
    setProfile((current) => ({ ...current, [name]: value }))
    setSaved(null)
  }

  async function commit() {
    setBusy(true)
    const result = await saveProfile(profile)
    setBusy(false)
    setSaved(result.stored)
    window.setTimeout(() => setSaved(null), 2600)
  }

  async function reopen(id) {
    const row = await readBrief(id)
    if (row?.payload) onReopen(row.payload)
  }

  async function remove(id) {
    await deleteBrief(id)
    setBriefs(await listBriefs())
  }

  return (
    <div className="profile">
      <button type="button" className="pf-back" onClick={onBack}>
        Back to the desk
      </button>

      <section className="pf-sheet">
        <div className="pf-sheet-head">
          <span className="pf-sheet-label">The writer</span>
          <span className="pf-rule" aria-hidden="true" />
        </div>

        <p className={`pf-signature${signature ? '' : ' is-empty'}`}>{signature || 'your name'}</p>
        <div className="pf-meta">
          {meta.length ? meta.map((part) => <span key={part}>{part}</span>) : <span>role · city · timezone</span>}
        </div>

        <img className="pf-signing" src="/mascot/profile-signing.png" alt="" aria-hidden="true" />
      </section>

      <section className="pf-cards">
        <div className="pf-card">
          <p className="pf-card-title">You</p>
          {YOU.map(([name, label, hint]) => (
            <Field key={name} name={name} label={label} hint={hint} value={profile[name]} onChange={change} />
          ))}
        </div>
        <div className="pf-card">
          <p className="pf-card-title">Your terms</p>
          {TERMS.map(([name, label, hint]) => (
            <Field
              key={name}
              name={name}
              label={label}
              hint={hint}
              type={name === 'revision_rounds' ? 'number' : 'text'}
              value={profile[name]}
              onChange={change}
            />
          ))}
        </div>
        <div className="pf-card">
          <p className="pf-card-title">Defaults</p>
          {DEFAULTS.map(([name, label, hint]) => (
            <Field key={name} name={name} label={label} hint={hint} value={profile[name]} onChange={change} />
          ))}
        </div>
      </section>

      <div className="pf-save-row">
        <button type="button" className="pf-save" onClick={commit} disabled={!loaded || busy}>
          {busy ? 'Saving' : 'Save profile'}
        </button>
        {saved ? (
          <span className="pf-saved">
            {saved === 'supabase' ? 'Saved to your account' : 'Saved in this browser'}
          </span>
        ) : null}
      </div>

      <section className="pf-history">
        <p className="pf-history-title">History ({briefs.length})</p>

        {briefs.length === 0 ? (
          <div className="pf-empty">
            <img src="/mascot/profile-tray.png" alt="" aria-hidden="true" />
            <p>Nothing in the tray yet. Save a brief on the send station and it lands here.</p>
          </div>
        ) : (
          <ul className="pf-tray">
            {briefs.map((brief) => (
              <li className="pf-brief" key={brief.id}>
                <button type="button" className="pf-brief-open" onClick={() => reopen(brief.id)}>
                  <span className="pf-brief-headline">{brief.headline}</span>
                  <span className="pf-brief-kind">{brief.project_type}</span>
                  <span className="pf-brief-stamps">
                    <span className="pf-stamp pf-stamp-confirmed">confirmed {brief.confirmed_count}</span>
                    <span className="pf-stamp pf-stamp-open">not said {brief.open_count}</span>
                  </span>
                  <span className="pf-brief-date">
                    {new Date(brief.created_at).toLocaleDateString('en-GB', {
                      day: 'numeric',
                      month: 'short',
                      year: 'numeric',
                    })}
                  </span>
                </button>
                <button type="button" className="pf-brief-remove" onClick={() => remove(brief.id)} aria-label="Remove from history">
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}

        <p className="pf-store-note">
          {supabaseReady
            ? 'History is kept against this browser only. No account, no password.'
            : 'History is kept in this browser only. No account, no server.'}
        </p>
      </section>
    </div>
  )
}
