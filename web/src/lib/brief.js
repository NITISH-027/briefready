export const TBC = 'To be confirmed'

/* The four screens print only the decisions this message actually needs: every
   row the client said something about, plus the ones the model marked relevant.
   The run still carries the whole checklist, so the counts stay whole and the
   agreement run has all twenty to score; this only chooses what is put in front
   of the user. A run with no `shown` list is shown in full, which is exactly
   how it behaved before this layer existed. */
export function visibleRun(run) {
  if (!run || !Array.isArray(run.rows)) return run
  const shown = run.shown
  if (!Array.isArray(shown) || shown.length === 0 || shown.length >= run.rows.length) return run
  const keep = new Set(shown)
  return {
    ...run,
    /* The stations print the rows this message needs, and the brief still
       counts the whole checklist, so nothing is dropped from the numbers. */
    allRows: run.rows,
    rows: run.rows.filter((row) => keep.has(row.id)),
    checklist_total: run.rows.length,
  }
}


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

export function splitQuestions(run, edits = {}) {
  const open = run.rows.filter((row) => lineState(row, edits[row.id]) !== 'assumed')
  return {
    clarify: open.filter((row) => row.status === 'Unclear'),
    decide: open.filter((row) => row.status === 'Missing'),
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

/* One hint list per kind of work, in the order the tray shows them. Multi-word
   hints score double, because "mobile app" is a decision and "app" is not. */
const TYPE_HINTS = [
  {
    id: 'ai_assistant',
    words: ['ai assistant', 'chatbot', 'chat bot', 'ai bot', 'ai agent', 'virtual assistant', 'llm', 'gpt', 'rag system'],
  },
  {
    id: 'video_editing',
    words: ['video edit', 'edit video', 'video editing', 'reels', 'footage', 'colour grade', 'color grade', 'subtitles', 'youtube video', 'video for'],
  },
  {
    id: 'security_review',
    words: ['security audit', 'penetration test', 'pentest', 'vulnerability', 'security review', 'security assessment'],
  },
  {
    id: 'mobile_app',
    words: ['mobile app', 'ios', 'android', 'app store', 'play store', 'iphone', 'flutter', 'react native'],
  },
  {
    id: 'ui_ux',
    words: ['ui design', 'ux design', 'wireframe', 'figma', 'design system', 'app design', 'user flow', 'ux'],
  },
  {
    id: 'automation',
    words: ['automate', 'automation', 'zapier', 'n8n', 'workflow', 'cron', 'scrape', 'integration between', 'rpa'],
  },
  {
    id: 'web_app',
    words: ['web app', 'web application', 'dashboard', 'saas', 'portal', 'admin panel', 'sign up', 'signup', 'database', 'crm', 'erp', 'registration form', 'booking system', 'admin export', 'ticket'],
  },
  {
    id: 'website',
    words: ['website', 'web site', 'landing page', 'homepage', 'home page', 'brochure site', 'portfolio'],
  },
  {
    id: 'branding',
    words: ['logo', 'brand identity', 'brand guidelines', 'rebrand', 'wordmark', 'brand kit', 'branding'],
  },
  {
    id: 'graphic_design',
    words: ['poster', 'flyer', 'banner', 'social media post', 'illustration', 'packaging design', 'graphic design', 'thumbnail'],
  },
  {
    id: 'print_design',
    words: ['menu design', 'visiting card', 'business card', 'standee', 'flex banner', 'print design', 'pamphlet', 'letterhead'],
  },
  {
    id: 'copywriting',
    words: ['copywriting', 'write copy', 'blog post', 'product description', 'newsletter', 'content writing', 'copy for'],
  },
  {
    id: 'photography',
    words: ['photoshoot', 'photo shoot', 'photography', 'photographer', 'product photos', 'headshot', 'product shots'],
  },
  {
    id: 'seo',
    words: ['seo', 'search ranking', 'keywords', 'backlinks', 'rank on google', 'google business'],
  },
  {
    id: 'presentation',
    words: ['pitch deck', 'presentation', 'slides', 'ppt', 'slide deck'],
  },
  {
    id: 'data_analysis',
    words: ['data analysis', 'power bi', 'tableau', 'analytics', 'dataset', 'excel report', 'data dashboard'],
  },
  {
    id: 'maintenance',
    words: ['maintenance', 'bug fix', 'fix bugs', 'bugfix', 'support retainer', 'amc', 'ongoing support'],
  },
  {
    id: 'performance',
    words: ['performance', 'page speed', 'core web vitals', 'lighthouse', 'load time', 'optimise', 'optimize speed', 'slow site'],
  },
]

/* Which kind of work the message is, from its own words. Returns null when
   nothing matches or when two kinds score the same, because a guess between two
   equal readings is not a detection: the person is asked instead, and the sheet
   never runs the wrong checklist without saying so. */
export function detectProjectType(text, available = []) {
  const lower = (text || '').toLowerCase()
  if (!lower.trim()) return null
  const scores = []
  for (const hint of TYPE_HINTS) {
    if (available.length && !available.includes(hint.id)) continue
    let score = 0
    for (const word of hint.words) {
      if (lower.includes(word)) score += word.includes(' ') ? 2 : 1
    }
    if (score > 0) scores.push({ id: hint.id, score })
  }
  if (!scores.length) return null
  scores.sort((a, b) => b.score - a.score)
  if (scores.length > 1 && scores[0].score === scores[1].score) return null
  return scores[0].id
}

export function suggestProjectType(text, available) {
  return detectProjectType(text, available)
}
