/* The one place a row's mark is decided, and the one place the tally is counted.

   Annotate, resolve and send all call these two functions, so the stations
   cannot disagree about the same run. A decision is:

     confirmed   the client's own words settle it
     unclear     the words touch it without settling it
     missing     the message is silent on it
     assumed     the person writing the brief has written an answer themselves

   The status itself comes from the server (api/status_engine.py) and is never
   recomputed here. This file only decides how a row is shown once a person has
   typed over it. */

export function markOf(row, edit) {
  if (edit && edit.value) return edit.assumed === false ? 'confirmed' : 'assumed'
  const status = (row.status || '').toLowerCase()
  if (status === 'confirmed') return 'confirmed'
  if (status === 'missing') return 'missing'
  return 'unclear'
}

/* The order the sheet prints them in, and the words it prints. */
export const MARKS = [
  { key: 'confirmed', label: 'CONFIRMED' },
  { key: 'unclear', label: 'UNCLEAR' },
  { key: 'missing', label: 'MISSING' },
  { key: 'assumed', label: 'ASSUMED' },
]

/* Counted from the rows, always. Nothing carries a count of its own, so the
   tally cannot drift away from the marks on the page. */
export function tallyOf(rows, edits = {}) {
  const tally = { confirmed: 0, unclear: 0, missing: 0, assumed: 0 }
  for (const row of rows) {
    tally[markOf(row, edits[row.id])] += 1
  }
  return MARKS.filter((entry) => entry.key !== 'assumed' || tally.assumed).map((entry) => ({
    key: entry.key,
    label: entry.label,
    count: tally[entry.key],
  }))
}

/* What the sheet prints as the answer to a decision: the client's own words
   when there are any, and what the person writing the brief typed when there
   is an answer of their own. */
export function answerOf(row, edit, mark) {
  if (edit && edit.value) return edit.value
  if (mark === 'confirmed' || mark === 'unclear') return row.span || ''
  return ''
}
