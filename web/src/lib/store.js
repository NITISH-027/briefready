/* Where a brief and a profile are kept.

   No accounts: a browser gets a random id the first time it saves anything, and
   that id is the only thing that ties a row to a person. The rows live in
   Supabase, reached with plain fetch against its REST endpoints, so the app
   gains no dependency.

   Every call falls back to this browser's own storage when Supabase is not
   configured, slow, or down. History is a convenience; the four stations must
   never wait on a database. */

const DEVICE_KEY = 'briefready.device'
const PROFILE_KEY = 'briefready.profile'
const BRIEFS_KEY = 'briefready.briefs'
const SUPABASE_URL = import.meta.env?.VITE_SUPABASE_URL || ''
const SUPABASE_KEY = import.meta.env?.VITE_SUPABASE_PUBLISHABLE_KEY || ''

export const supabaseReady = Boolean(SUPABASE_URL && SUPABASE_KEY)

let cachedDeviceId = null

export function deviceId() {
  if (cachedDeviceId) return cachedDeviceId
  try {
    const held = window.localStorage.getItem(DEVICE_KEY)
    if (held) {
      cachedDeviceId = held
      return held
    }
    const fresh = crypto.randomUUID()
    window.localStorage.setItem(DEVICE_KEY, fresh)
    cachedDeviceId = fresh
    return fresh
  } catch {
    cachedDeviceId = 'no-store'
    return cachedDeviceId
  }
}

async function rest(path, options = {}) {
  const response = await fetch(`${SUPABASE_URL}/rest/v1/${path}`, {
    ...options,
    headers: {
      apikey: SUPABASE_KEY,
      Authorization: `Bearer ${SUPABASE_KEY}`,
      'x-device-id': deviceId(),
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
  })
  if (!response.ok) throw new Error(`supabase ${response.status}`)
  if (response.status === 204) return null
  const text = await response.text()
  return text ? JSON.parse(text) : null
}

export const EMPTY_PROFILE = {
  full_name: '',
  role: '',
  studio: '',
  city: '',
  timezone: '',
  email: '',
  phone: '',
  portfolio: '',
  currency: 'INR',
  rate: '',
  timeline: '',
  payment_terms: '',
  revision_rounds: 2,
  out_of_scope: '',
  default_project_type: 'website',
  email_tone: 'short',
}

function localProfile() {
  try {
    const raw = window.localStorage.getItem(PROFILE_KEY)
    return raw ? { ...EMPTY_PROFILE, ...JSON.parse(raw) } : { ...EMPTY_PROFILE }
  } catch {
    return { ...EMPTY_PROFILE }
  }
}

function localBriefs() {
  try {
    const raw = window.localStorage.getItem(BRIEFS_KEY)
    return raw ? JSON.parse(raw) : []
  } catch {
    return []
  }
}

function keepBriefs(briefs) {
  try {
    window.localStorage.setItem(BRIEFS_KEY, JSON.stringify(briefs.slice(0, 50)))
  } catch {
    /* a full or blocked store costs history, never the page */
  }
}

export async function loadProfile() {
  if (!supabaseReady) return localProfile()
  try {
    const rows = await rest(`profiles?device_id=eq.${encodeURIComponent(deviceId())}&select=*`)
    if (rows && rows[0]) return { ...EMPTY_PROFILE, ...rows[0] }
    return { ...EMPTY_PROFILE }
  } catch {
    return localProfile()
  }
}

export async function saveProfile(profile) {
  const clean = { ...EMPTY_PROFILE, ...profile, device_id: deviceId(), updated_at: new Date().toISOString() }
  try {
    window.localStorage.setItem(PROFILE_KEY, JSON.stringify(clean))
  } catch {
    /* ignore */
  }
  if (!supabaseReady) return { stored: 'local' }
  try {
    await rest('profiles', {
      method: 'POST',
      headers: { Prefer: 'resolution=merge-duplicates,return=minimal' },
      body: JSON.stringify([clean]),
    })
    return { stored: 'supabase' }
  } catch {
    return { stored: 'local' }
  }
}

function sortNewestFirst(rows) {
  return [...rows].sort((a, b) => {
    const ta = Date.parse(a?.created_at || 0) || 0
    const tb = Date.parse(b?.created_at || 0) || 0
    return tb - ta
  })
}

function mergeBriefs(serverRows, localRows) {
  const byId = new Map()
  for (const row of localRows || []) {
    if (row?.id) byId.set(row.id, row)
  }
  for (const row of serverRows || []) {
    if (row?.id) byId.set(row.id, row)
  }
  return sortNewestFirst(Array.from(byId.values()))
}

export async function listBriefs() {
  const local = localBriefs()
  if (!supabaseReady) return sortNewestFirst(local)
  try {
    const rows = await rest(
      `briefs?device_id=eq.${encodeURIComponent(deviceId())}&select=id,headline,project_type,confirmed_count,open_count,created_at&order=created_at.desc&limit=50`,
    )
    return mergeBriefs(rows || [], local)
  } catch (err) {
    console.warn('[BriefReady] Could not load history from server, showing local copy:', err)
    return sortNewestFirst(local)
  }
}

export async function saveBrief({ headline, projectType, sourceText, payload, confirmedCount, openCount }) {
  const row = {
    device_id: deviceId(),
    headline: headline || 'Untitled brief',
    project_type: projectType || 'website',
    source_text: sourceText || '',
    payload,
    confirmed_count: confirmedCount || 0,
    open_count: openCount || 0,
    created_at: new Date().toISOString(),
  }
  const local = { ...row, id: crypto.randomUUID() }
  keepBriefs([local, ...localBriefs()])
  if (!supabaseReady) return { stored: 'local', id: local.id, error: null }
  try {
    const saved = await rest('briefs?select=id', {
      method: 'POST',
      headers: { Prefer: 'return=representation' },
      body: JSON.stringify([row]),
    })
    const remoteId = saved?.[0]?.id
    if (remoteId && remoteId !== local.id) {
      keepBriefs(localBriefs().map((entry) => (entry.id === local.id ? { ...entry, id: remoteId } : entry)))
    }
    return { stored: 'supabase', id: remoteId || local.id, error: null }
  } catch (err) {
    console.warn('[BriefReady] Could not save brief to server, kept locally:', err)
    return { stored: 'local', id: local.id, error: err?.message || 'save_failed' }
  }
}

export async function readBrief(id) {
  if (!supabaseReady) return localBriefs().find((entry) => entry.id === id) || null
  try {
    const rows = await rest(`briefs?id=eq.${encodeURIComponent(id)}&select=*`)
    if (rows && rows[0]) return rows[0]
    return localBriefs().find((entry) => entry.id === id) || null
  } catch {
    return localBriefs().find((entry) => entry.id === id) || null
  }
}

export async function deleteBrief(id) {
  keepBriefs(localBriefs().filter((entry) => entry.id !== id))
  if (!supabaseReady) return true
  try {
    await rest(`briefs?id=eq.${encodeURIComponent(id)}`, { method: 'DELETE' })
    return true
  } catch (err) {
    console.warn('[BriefReady] Could not delete brief from server, removed locally:', err)
    return false
  }
}
