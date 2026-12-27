import { useLayoutEffect, useRef, useState } from 'react'

/* The desk is drawn once at its measured size and then scaled to whatever
   window it lands in, so a 14 inch laptop, a 15 inch laptop and a 27 inch
   monitor all see the same composition, complete, with no sideways scroll and
   nothing pushed below the fold. Below 900 wide there is no room to show the
   whole sheet legibly, so it fits the width and the page scrolls instead. */

const DESIGN_WIDTH = 1440

/* No height fitting, no 65% floor, no single-sheet rule. Those rules rescaled
   the whole desk every time the sheet grew a few pixels, which read as the app
   zooming under your hand, and made every measurement taken while a note was
   opening wrong. The desk is drawn at its design width and the page scrolls.
   The only scale left is a shrink when the window is narrower than the design,
   and that changes with the window, never with the content. */
/* Below this width the desk stops being a scaled sheet and becomes a narrow
   column of its own. Scaling 1440 down to a phone produced a readable
   composition only at postage-stamp size, so the narrow layout is real CSS
   instead: the same paper, one column, notes stacked under the message. */
const NARROW_WIDTH = 900

export default function DeskFit({ children }) {
  const [scale, setScale] = useState(1)
  const [narrow, setNarrow] = useState(false)

  useLayoutEffect(() => {
    const measure = () => {
      const isNarrow = window.innerWidth < NARROW_WIDTH
      const next = isNarrow ? 1 : Math.min(1, window.innerWidth / DESIGN_WIDTH)
      setNarrow(isNarrow)
      setScale((prev) => (Math.abs(prev - next) < 0.002 ? prev : next))
    }
    measure()
    window.addEventListener('resize', measure)
    window.addEventListener('orientationchange', measure)
    return () => {
      window.removeEventListener('resize', measure)
      window.removeEventListener('orientationchange', measure)
    }
  }, [])

  const bgMode =
    typeof window === 'undefined'
      ? 'off'
      : new URLSearchParams(window.location.search).get('bg') || 'off'

  return (
    <div className={`desk-fit desk-fit--${bgMode}${narrow ? ' desk-fit--narrow' : ''}`}>
      <div className="desk-ambient" aria-hidden="true">
        <span className="amb amb-a" />
        <span className="amb amb-b" />
        <span className="amb amb-c" />
        <span className="prop prop-paper" />
        <span className="prop prop-pencil" />
        <span className="prop prop-clip" />
        <span className="prop prop-note" />
      </div>
      <div
        className="desk-fit-inner"
        style={{ transform: scale === 1 ? 'none' : `scale(${scale})` }}
      >
        {children}
      </div>
    </div>
  )
}
