import { useEffect, useRef, useState } from 'react'

/* Momo on the landing page.

   One character everywhere: a cream blob, thick ink outline, two eyes, two
   arms, left side solid, right side dashed with two chunks missing. Arms are
   cream limbs with the same 6.5 outline as the body, ending in a rounded
   mitten, so the hero and the small ones read as the same drawing scaled.

   It is also the one interactive thing on the page: the pointer lifts and
   tilts it, the eyes follow the cursor, and a click makes it blink. Under
   prefers-reduced-motion it holds still: no lift, no eye tracking, no blink.

   Motion states, all CSS, no dependency:
     idle      breathing, arms swaying
     thinking  squashing, three dots above the head
     success   the dashed half fills in from left to right, then one hop

   The fill is a solid copy of the dashed path laid on top, with pathLength
   normalised to 100 so one dasharray works for any pose. */

const STANDING_FILL =
  'M52 196 C 34 188, 26 162, 28 140 C 30 96, 58 54, 96 40 C 100 38.5, 104 38, 108 38 C 122 38, 134 44, 142 54 C 131 60, 130 74, 148 80 C 158 94, 164 108, 164 124 C 152 130, 148 146, 154 152 C 158 166, 158 182, 152 190 C 150 194, 147 196, 144 196 Z'
const STANDING_SOLID =
  'M52 196 C 34 188, 26 162, 28 140 C 30 96, 58 54, 96 40 C 100 38.5, 104 38, 108 38 C 120 38, 130 42, 140 50'
const STANDING_DASH =
  'M140 50 C 131 60, 130 74, 148 80 C 158 94, 164 108, 164 124 C 152 130, 148 146, 154 152 C 158 166, 158 182, 152 190 C 150 194, 147 196, 144 196'

const PEEK_FILL =
  'M30 112 C 30 64, 58 28, 100 28 C 126 28, 144 40, 154 58 C 144 64, 142 76, 162 82 C 165 92, 166 102, 166 112 Z'
const PEEK_SOLID = 'M30 112 C 30 64, 58 28, 100 28 C 118 28, 133 34, 146 48'
const PEEK_DASH = 'M146 48 C 144 62, 142 76, 162 82 C 165 92, 166 102, 166 112'

/* Outline weight is one number everywhere: the body, the limbs and the
   mittens all carry 6.5. A limb is drawn as an ink band with a cream core
   laid over it, so (30 - 17) / 2 = 6.5 of ink shows on each side. */
const INK_W = 6.5
const LIMB_BAND = 30
const LIMB_CORE = 17

/* The outline is one weight relative to the body, not one weight in user
   units: the peeking body is drawn 84 units tall and the standing body 175,
   so the peek stroke is scaled down by the same ratio. Measured on screen,
   every pose carries 3.7% of its body height in ink. */
const BODY_H_STANDING = 175
const BODY_H_PEEK = 84
const PEEK_STROKE = +(6.5 * (BODY_H_PEEK / BODY_H_STANDING)).toFixed(2)
/* The dash rhythm follows the same rule: 13 / 12 on the 175-tall body, so
   6.2 / 5.8 on the 84-tall peeking one. */

const POSES = {
  peek: { box: '0 0 200 120', eyes: [100, 72, 20, 9, 11], sw: PEEK_STROKE },
  wave: { box: '-24 0 224 220', eyes: [100, 98, 26, 10, 12.5], sw: 6.5 },
  check: { box: '-24 -6 224 226', eyes: [100, 98, 26, 10, 12.5], sw: 6.5 },
  point: { box: '-60 0 260 220', eyes: [100, 98, 26, 10, 12.5], sw: 6.5 },
}

function useReducedMotion() {
  const [reduce, setReduce] = useState(
    () => typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  )
  useEffect(() => {
    const query = window.matchMedia('(prefers-reduced-motion: reduce)')
    const onChange = () => setReduce(query.matches)
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [])
  return reduce
}

function Mitten({ cx, cy, rx = 13, ry = 12, sw = INK_W }) {
  return <ellipse cx={cx} cy={cy} rx={rx} ry={ry} fill="var(--paper)" stroke="currentColor" strokeWidth={sw} />
}

/* A cream limb with the body's outline weight, ending in a mitten. The cream
   core is laid over the mitten so the wrist has no line across it: the limb
   flows into the hand. */
function Limb({ d, hand, className = '' }) {
  return (
    <g className={className}>
      <path d={d} fill="none" stroke="currentColor" strokeWidth={LIMB_BAND} strokeLinecap="round" />
      <Mitten cx={hand[0]} cy={hand[1]} rx={hand[2]} ry={hand[3]} />
      <path d={d} fill="none" stroke="var(--paper)" strokeWidth={LIMB_CORE} strokeLinecap="round" />
    </g>
  )
}

function Arms({ pose }) {
  const rest = (
    <Limb className="momo-arm momo-arm-r" d="M158 116 C 168 116, 174 115, 180 114" hand={[184, 114, 15, 11]} />
  )
  if (pose === 'wave') {
    return (
      <g>
        <Limb className="momo-arm momo-arm-l" d="M40 130 C 20 122, 10 104, 6 88" hand={[5, 76, 17, 13]} />
        {rest}
      </g>
    )
  }
  if (pose === 'check') {
    return (
      <g>
        <rect x="-14" y="2" width="46" height="46" rx="5" fill="var(--paper)" stroke="currentColor" strokeWidth={INK_W} />
        <path d="M-2 25 L 7 34 L 23 14" fill="none" stroke="currentColor" strokeWidth={INK_W} strokeLinecap="round" />
        <Limb className="momo-arm momo-arm-l" d="M40 128 C 22 112, 14 96, 14 68" hand={[14, 54, 17, 13.5]} />
        {rest}
      </g>
    )
  }
  if (pose === 'point') {
    return (
      <g>
        <Limb className="momo-arm momo-arm-l" d="M40 150 C 16 152, -8 148, -24 144" hand={[-34, 141, 17, 12.5]} />
        {rest}
      </g>
    )
  }
  return (
    <g>
      <Limb className="momo-arm momo-arm-l" d="M40 150 C 16 152, -8 148, -24 144" hand={[-34, 141, 15, 12]} />
      {rest}
    </g>
  )
}

function Eyes({ open, cx, cy, gap, rx, ry }) {
  if (!open) {
    return (
      <g stroke="currentColor" strokeWidth="6" strokeLinecap="round">
        <path d={`M${cx - gap - rx} ${cy} L${cx - gap + rx} ${cy}`} />
        <path d={`M${cx + gap - rx} ${cy} L${cx + gap + rx} ${cy}`} />
      </g>
    )
  }
  return (
    <g>
      <ellipse cx={cx - gap} cy={cy} rx={rx} ry={ry} fill="currentColor" />
      <ellipse cx={cx + gap} cy={cy} rx={rx} ry={ry} fill="currentColor" />
      <circle cx={cx - gap - 4} cy={cy - 5} r="2.6" fill="var(--paper)" />
      <circle cx={cx + gap - 4} cy={cy - 5} r="2.6" fill="var(--paper)" />
    </g>
  )
}

/* The solid copy of the dashed edge, drawn on top. pathLength normalises the
   length to 100 so one dasharray hides it in any pose, and the success state
   walks the offset to 0 to make the dashes fill in from the top down. */
function EdgeFill({ d, sw, progress = null }) {
  return (
    <path
      className="momo-fill"
      style={progress === null ? undefined : { strokeDashoffset: 100 - Math.max(0, Math.min(1, progress)) * 100 }}
      d={d}
      pathLength="100"
      fill="none"
      stroke="currentColor"
      strokeWidth={sw}
      strokeLinecap="round"
    />
  )
}

function Dots() {
  return (
    <g className="momo-dots" aria-hidden="true">
      <circle cx="150" cy="16" r="4.4" fill="currentColor" />
      <circle cx="168" cy="10" r="4.4" fill="currentColor" />
      <circle cx="186" cy="16" r="4.4" fill="currentColor" />
    </g>
  )
}

export default function Momo({
  pose = 'wave',
  state = 'idle',
  progress = null,
  className = '',
  label = 'Momo, the BriefReady mascot. Press to make it blink.',
}) {
  const config = POSES[pose] ?? POSES.wave
  const [cx, cy, gap, rx, ry] = config.eyes
  const svgRef = useRef(null)
  const eyesRef = useRef(null)
  const timer = useRef(0)
  const [blink, setBlink] = useState(false)
  const reduce = useReducedMotion()

  useEffect(() => {
    if (reduce) {
      if (eyesRef.current) eyesRef.current.removeAttribute('transform')
      return undefined
    }
    let frame = 0
    let last = null
    function onMove(event) {
      last = event
      if (frame) return
      frame = window.requestAnimationFrame(() => {
        frame = 0
        const svg = svgRef.current
        const eyes = eyesRef.current
        if (!svg || !eyes || !last) return
        const rect = svg.getBoundingClientRect()
        if (!rect.width || !rect.height) return
        const midX = rect.left + rect.width / 2
        const midY = rect.top + rect.height / 2
        const dx = Math.max(-4, Math.min(4, ((last.clientX - midX) / rect.width) * 22))
        const dy = Math.max(-3, Math.min(3, ((last.clientY - midY) / rect.height) * 18))
        eyes.setAttribute('transform', `translate(${dx.toFixed(2)} ${dy.toFixed(2)})`)
      })
    }
    window.addEventListener('mousemove', onMove, { passive: true })
    return () => {
      window.removeEventListener('mousemove', onMove)
      if (frame) window.cancelAnimationFrame(frame)
    }
  }, [reduce])

  useEffect(() => () => window.clearTimeout(timer.current), [])

  function blinkOnce() {
    if (reduce) return
    setBlink(true)
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setBlink(false), 140)
  }

  function onKeyDown(event) {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      blinkOnce()
    }
  }

  const peek = pose === 'peek'

  return (
    <span
      className={`momo momo-${pose}${className ? ` ${className}` : ''}`}
      data-state={state}
      role="button"
      tabIndex={0}
      aria-label={label}
      onClick={blinkOnce}
      onKeyDown={onKeyDown}
    >
      <svg ref={svgRef} className="momo-svg" viewBox={config.box} aria-hidden="true" focusable="false">
        <g className="momo-body">
          {peek ? (
            <g>
              <path d={PEEK_FILL} fill="var(--paper)" />
              <path d={PEEK_SOLID} fill="none" stroke="currentColor" strokeWidth={config.sw} strokeLinecap="round" />
              <path
                d={PEEK_DASH}
                fill="none"
                stroke="currentColor"
                strokeWidth={config.sw}
                strokeLinecap="round"
                strokeDasharray="6.2 5.8"
              />
              <EdgeFill d={PEEK_DASH} sw={config.sw} progress={progress} />
              <Mitten cx={44} cy={104} rx={15} ry={11} sw={config.sw} />
              <Mitten cx={172} cy={104} rx={15} ry={11} sw={config.sw} />
            </g>
          ) : (
            <g>
              <Arms pose={pose} />
              <path d={STANDING_FILL} fill="var(--paper)" />
              <path d={STANDING_SOLID} fill="none" stroke="currentColor" strokeWidth={INK_W} strokeLinecap="round" />
              <path
                d={STANDING_DASH}
                fill="none"
                stroke="currentColor"
                strokeWidth={INK_W}
                strokeLinecap="round"
                strokeDasharray="13 12"
              />
              <EdgeFill d={STANDING_DASH} sw={INK_W} progress={progress} />
              <path
                d="M68 196 C 68 208, 75 213, 82 213 C 90 213, 95 207, 95 196"
                fill="var(--paper)"
                stroke="currentColor"
                strokeWidth={INK_W}
                strokeLinecap="round"
              />
              <path
                d="M108 196 C 108 207, 113 213, 121 213 C 128 213, 135 208, 135 196"
                fill="var(--paper)"
                stroke="currentColor"
                strokeWidth={INK_W}
                strokeLinecap="round"
              />
            </g>
          )}
          <g ref={eyesRef} className="momo-eyes">
            <Eyes open={!blink} cx={cx} cy={cy} gap={gap} rx={rx} ry={ry} />
          </g>
          <Dots />
        </g>
      </svg>
    </span>
  )
}
