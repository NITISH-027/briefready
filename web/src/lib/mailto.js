/* The open questions, written into a mailto: the person sends from their own
   mail client. Nothing is posted anywhere: this file only builds a string, and
   the app only opens it.

   A mailto: carries a limited amount before a mail client silently truncates
   it, so the questions are split across parts rather than cut. Each part is a
   complete set of whole questions, never half of one. */

export const MAIL_SUBJECT = 'The questions from BriefReady on this brief'
export const MAIL_BODY_MAX = 2000
const CREDIT = 'This brief came from BriefReady.'

const STATUS_WORD = {
  confirmed: 'confirmed by their words',
  assumed: 'assumed, not theirs',
  unclear: 'touched on, not settled',
  missing: 'not mentioned at all',
}

function blockFor(row, index, mark) {
  return [
    `${index + 1}. ${row.decision || row.question}`,
    `   status: ${STATUS_WORD[mark] || 'not settled'}`,
    `   default: ${row.default || 'none'}`,
    `   question: ${row.question}`,
  ].join('\n')
}

/* Whole questions, grouped so no part's body passes MAIL_BODY_MAX. */
export function mailBodies(rows, marks) {
  const blocks = rows.map((row, index) => blockFor(row, index, marks[row.id]))
  const parts = []
  let current = []
  let length = 0

  for (const block of blocks) {
    const separator = current.length ? 2 : 0
    if (current.length && length + separator + block.length + CREDIT.length + 2 > MAIL_BODY_MAX) {
      parts.push(current)
      current = []
      length = 0
    }
    length += (current.length ? 2 : 0) + block.length
    current.push(block)
  }
  if (current.length) parts.push(current)

  return parts.map((group) => `${group.join('\n\n')}\n\n${CREDIT}`)
}

export function mailtoLinks(rows, marks) {
  return mailBodies(rows, marks).map(
    (body) => `mailto:?subject=${encodeURIComponent(MAIL_SUBJECT)}&body=${encodeURIComponent(body)}`,
  )
}
