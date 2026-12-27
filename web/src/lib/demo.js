/* The recorded sample.

   "see it on a real request" replays one complete session so the four stations
   have something to show before anyone pastes anything.

   The run lives in `demo-run.json`, next to this file, because two programs
   have to agree about it: this app and `api/status_engine.py`. The JSON holds
   only what a model would have returned - the client's own spans and its two
   flags - plus the rows the engine computed from them. `tests/test_demo.py`
   re-runs the engine over the same spans and fails if a single status here
   differs, so the sample can never drift away from the marking rules.

   There is no stored tally and no stored answer. Both are counted from the
   rows, in `src/lib/marks.js`, the same way a live run is. */

import DEMO_RUN from './demo-run.json'

export const DEMO_SOURCE = DEMO_RUN.source_text

export const DEMO_CHECKLISTS = [
  { id: 'website', label: 'Website' },
  { id: 'web_app', label: 'Web app' },
  { id: 'mobile_app', label: 'Mobile app' },
  { id: 'automation', label: 'Automation' },
]

export const DEMO_MAX_CHARS = 8000

export const DEMO_ROWS = DEMO_RUN.rows

export { DEMO_RUN }
