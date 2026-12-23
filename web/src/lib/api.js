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
  const response = await fetch('/api/checklists')
  return readJson(response)
}

export async function runCheck({ text, projectType }) {
  const response = await fetch('/api/check', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ text, project_type: projectType }),
  })
  return readJson(response)
}

export async function runRecorded(projectType) {
  const response = await fetch('/api/check/recorded', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ project_type: projectType }),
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
