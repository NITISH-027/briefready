export const TBC = 'To be confirmed'

export function lineState(row, edit) {
  if (edit?.assumed) return 'assumed'
  return row.status === 'Confirmed' ? 'confirmed' : 'open'
}

export function briefLine(row, edit) {
  const state = lineState(row, edit)
  if (state === 'assumed') return edit.value
  if (state === 'confirmed') return row.span
  return TBC
}

export function sectionTitle(sections, id) {
  const found = (sections || []).find((section) => section.id === id)
  return found ? `${id}. ${found.title}` : id
}

export function buildDeliverables(run, edits) {
  return run.rows
    .filter((row) => lineState(row, edits[row.id]) !== 'open' && row.deliverable)
    .map((row) => ({
      id: row.id,
      text: row.deliverable,
      assumed: lineState(row, edits[row.id]) === 'assumed',
    }))
}

export function splitQuestions(run) {
  return {
    clarify: run.rows.filter((row) => row.status === 'Unclear'),
    decide: run.rows.filter((row) => row.status === 'Missing'),
  }
}

function groupedRows(run) {
  const order = []
  const bySection = new Map()
  for (const row of run.rows) {
    if (!bySection.has(row.section)) {
      bySection.set(row.section, [])
      order.push(row.section)
    }
    bySection.get(row.section).push(row)
  }
  return order.map((id) => ({ id, rows: bySection.get(id) }))
}

export function briefText({ run, edits, authorName }) {
  const sections = run.checklist?.sections || []
  const who = authorName.trim()
  const lines = []
  lines.push(`PROJECT BRIEF — ${run.checklist?.label || run.project_type}`)
  lines.push(`Built from the client's own words. Anything unsettled prints ${TBC}.`)
  lines.push('')

  for (const group of groupedRows(run)) {
    lines.push(sectionTitle(sections, group.id).toUpperCase())
    for (const row of group.rows) {
      const state = lineState(row, edits[row.id])
      const line = briefLine(row, edits[row.id])
      if (state === 'assumed') {
        lines.push(`- ${row.decision}: ${line} [assumed by ${who || 'you'}]`)
      } else if (state === 'confirmed') {
        lines.push(`- ${row.decision}: "${line}"`)
      } else {
        lines.push(`- ${row.decision}: ${TBC}`)
      }
    }
    lines.push('')
  }

  const deliverables = buildDeliverables(run, edits)
  lines.push('DELIVERABLES')
  if (deliverables.length === 0) {
    lines.push('- None agreed yet: no line is confirmed or assumed.')
  } else {
    for (const item of deliverables) {
      lines.push(`- ${item.text}${item.assumed ? ` [assumed by ${who || 'you'}]` : ''}`)
    }
  }
  lines.push('')
  lines.push(
    `${TBC} means the client's message did not settle it. Those lines are not part of the agreement yet.`,
  )
  lines.push('No price, hours or days are included in this brief.')
  return lines.join('\n')
}

export function questionsText(kind, rows) {
  const title = kind === 'clarify' ? 'Clarify these' : 'Decide these'
  const intro =
    kind === 'clarify'
      ? 'Your words, and what I need them to mean:'
      : 'These did not come up, so here is what I will assume unless you say otherwise:'
  const lines = [title, intro, '']
  rows.forEach((row, index) => {
    lines.push(`${index + 1}. ${row.question}`)
    if (kind === 'clarify' && row.span) {
      lines.push(`   You said: "${row.span}"`)
    }
    lines.push(`   Default if it stays open: ${row.default}`)
    lines.push('')
  })
  return lines.join('\n').trimEnd() + '\n'
}

export function bothListsText(clarify, decide) {
  return [questionsText('clarify', clarify), questionsText('decide', decide)].join('\n\n')
}

const TYPE_HINTS = [
  {
    id: 'mobile_app',
    words: ['ios', 'android', 'app store', 'play store', 'mobile app', 'iphone', 'flutter', 'react native'],
  },
  {
    id: 'automation',
    words: ['automate', 'automation', 'script', 'zapier', 'workflow', 'bot', 'cron', 'scrape', 'integration between'],
  },
  {
    id: 'web_app',
    words: ['dashboard', 'login', 'sign up', 'signup', 'saas', 'portal', 'admin panel', 'users', 'subscription', 'database'],
  },
  {
    id: 'website',
    words: ['website', 'landing page', 'web site', 'portfolio', 'brochure', 'menu', 'pages', 'homepage'],
  },
]

export function suggestProjectType(text, available) {
  const lower = (text || '').toLowerCase()
  if (!lower.trim()) return null
  let best = null
  let bestScore = 0
  for (const hint of TYPE_HINTS) {
    if (available.length && !available.includes(hint.id)) continue
    let score = 0
    for (const word of hint.words) {
      if (lower.includes(word)) score += word.includes(' ') ? 2 : 1
    }
    if (score > bestScore) {
      bestScore = score
      best = hint.id
    }
  }
  return best
}
