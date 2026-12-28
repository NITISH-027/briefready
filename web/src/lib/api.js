/* A dropped connection, a sleeping free instance or a blocked request all fail
   the same way in the browser: "Failed to fetch", which tells a judge nothing.
   Every call goes through here so the message says what happened and what to
   do about it. */
async function call(url, options) {
  let response
  try {
    response = await fetch(url, options)
  } catch (error) {
    const wrapped = new Error(
      'The check could not reach the server. If the app is on a free host it may have been asleep, so wait a moment and try again.',
    )
    wrapped.code = 'network'
    throw wrapped
  }
  return response
}

async function readJson(response) {
  let body = null
  try {
    body = await response.json()
  } catch {
    body = null
  }
  if (!response.ok) {
    const message =
      body?.error?.message ||
      `The server answered ${response.status}. If this is the deployed app, check its logs.`
    const error = new Error(message)
    error.code = body?.error?.code || 'http_error'
    error.status = response.status
    throw error
  }
  return body
}

export async function fetchChecklists() {
  const response = await call('/api/checklists')
  return readJson(response)
}

export async function runCheck({ text, projectType }) {
  const response = await call('/api/check', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ text, project_type: projectType }),
  })
  return readJson(response)
}

export async function classifyRequest({ text }) {
  const response = await call('/api/classify', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ text }),
  })
  return readJson(response)
}

export async function runMerge({ reply, projectType, rows }) {
  const response = await call('/api/merge', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ reply, project_type: projectType, rows }),
  })
  return readJson(response)
}

export async function runRecorded(projectType) {
  const response = await call('/api/check/recorded', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ project_type: projectType }),
  })
  return readJson(response)
}

export async function extractImage(file) {
  const form = new FormData()
  form.append('file', file)
  const response = await call('/api/extract-image', {
    method: 'POST',
    body: form,
  })
  return readJson(response)
}

export async function copyToClipboard(text) {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text)
    return true
  }
  const area = document.createElement('textarea')
  area.value = text
  area.setAttribute('readonly', '')
  area.style.position = 'fixed'
  area.style.top = '-1000px'
  document.body.appendChild(area)
  area.select()
  const ok = document.execCommand('copy')
  document.body.removeChild(area)
  return ok
}
