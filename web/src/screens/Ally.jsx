import { useEffect, useRef, useState } from 'react'

/* Momo at the desk. Same blob as the landing, but here it is doing the work of
   the station it stands on: a pencil at paste, a magnifier at annotate, a
   stamp at resolve, the torn slip at send.

   Its dashed half is the progress: `progress` fills it as decisions settle, so
   the character is the checklist. All motion is CSS; with reduced motion it
   holds a pose and nothing travels. */

const INK = 6.5
const BAND = 30
const CORE = 17

const BODY =
  'M52 196 C 34 188, 26 162, 28 140 C 30 96, 58 54, 96 40 C 100 38.5, 104 38, 108 38 C 122 38, 134 44, 142 54 C 131 60, 130 74, 148 80 C 158 94, 164 108, 164 124 C 152 130, 148 146, 154 152 C 158 166, 158 182, 152 190 C 150 194, 147 196, 144 196 Z'
const SOLID = 'M52 196 C 34 188, 26 162, 28 140 C 30 96, 58 54, 96 40 C 100 38.5, 104 38, 108 38 C 120 38, 130 42, 140 50'
const DASH =
  'M140 50 C 131 60, 130 74, 148 80 C 158 94, 164 108, 164 124 C 152 130, 148 146, 154 152 C 158 166, 158 182, 152 190 C 150 194, 147 196, 144 196'

function Arm({ d, hand, className = '' }) {
  return (
    <g className={className}>
      <path d={d} fill="none" stroke="currentColor" strokeWidth={BAND} strokeLinecap="round" />
      <ellipse cx={hand[0]} cy={hand[1]} rx={hand[2]} ry={hand[3]} fill="var(--paper)" stroke="currentColor" strokeWidth={INK} />
      <path d={d} fill="none" stroke="var(--paper)" strokeWidth={CORE} strokeLinecap="round" />
    </g>
  )
}

function Eyes() {
  return (
    <g className="a-eyes">
      <ellipse cx="74" cy="98" rx="10" ry="12.5" fill="currentColor" />
      <ellipse cx="126" cy="98" rx="10" ry="12.5" fill="currentColor" />
      <circle cx="70" cy="93" r="2.6" fill="var(--paper)" />
      <circle cx="122" cy="93" r="2.6" fill="var(--paper)" />
    </g>
  )
}

function Prop({ station }) {
  if (station === 'paste') {
    return (
      <g className="a-prop" transform="translate(100 128) scale(1.38) translate(-100 -128)">
        <Arm d="M40 150 C 16 152, 2 146, -12 138" hand={[-20, 135, 15, 12]} />
        <g transform="rotate(-8 -20 135)">
          <rect x="-70" y="106" width="52" height="58" rx="4" fill="var(--paper)" stroke="currentColor" strokeWidth={INK} />
          <path d="M-58 120h28M-58 132h28M-58 144h18" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
        </g>
        <g className="a-pencil">
          <Arm d="M158 116 C 174 122, 184 130, 190 138" hand={[194, 142, 15, 12]} />
          <g transform="rotate(38 194 142)">
            <rect x="188" y="86" width="12" height="52" fill="var(--paper)" stroke="currentColor" strokeWidth="5" />
            <path d="M188 138 L194 152 L200 138" fill="currentColor" />
          </g>
        </g>
      </g>
    )
  }
  if (station === 'annotate') {
    return (
      <g className="a-prop" transform="translate(100 128) scale(1.38) translate(-100 -128)">
        <Arm d="M40 150 C 16 152, -8 148, -24 144" hand={[-32, 141, 15, 12]} />
        <g>
          <Arm d="M158 116 C 176 112, 188 104, 196 96" hand={[200, 92, 15, 12]} />
          <g className="a-glass" transform="rotate(-32 200 92)">
            <circle cx="200" cy="66" r="27" fill="var(--paper)" fillOpacity="0.5" stroke="currentColor" strokeWidth={INK} />
            <path d="M200 92 L200 120" stroke="currentColor" strokeWidth="11" strokeLinecap="round" />
          </g>
        </g>
      </g>
    )
  }
  if (station === 'resolve') {
    return (
      <g className="a-prop" transform="translate(100 128) scale(1.38) translate(-100 -128)">
        <Arm d="M40 150 C 30 166, 46 176, 62 176" hand={[66, 176, 14, 11]} />
        <Arm d="M158 148 C 170 164, 154 176, 138 176" hand={[134, 176, 14, 11]} />
        <g className="a-stamp">
          <rect x="88" y="150" width="24" height="18" rx="3" fill="var(--paper)" stroke="currentColor" strokeWidth={INK} />
          <rect x="74" y="168" width="52" height="14" rx="3" fill="currentColor" />
          <g className="a-puff">
            <circle cx="60" cy="186" r="4" fill="currentColor" opacity="0" />
            <circle cx="140" cy="186" r="3.4" fill="currentColor" opacity="0" />
          </g>
        </g>
      </g>
    )
  }
  return (
    <g className="a-prop" transform="translate(100 128) scale(1.38) translate(-100 -128)">
      <Arm d="M40 150 C 16 152, -8 148, -24 144" hand={[-32, 141, 15, 12]} />
      <g transform="rotate(-6 -32 141)">
        <rect x="-74" y="118" width="46" height="32" rx="2" fill="var(--paper)" stroke="currentColor" strokeWidth={INK} />
        <path d="M-74 118 L-51 136 L-28 118" fill="none" stroke="currentColor" strokeWidth="4" />
      </g>
      <Arm d="M158 110 C 174 100, 184 88, 188 76" hand={[192, 70, 15, 12]} />
      <g className="a-slip" transform="rotate(9 192 70)">
        <rect x="166" y="20" width="56" height="44" rx="2" fill="var(--paper)" stroke="currentColor" strokeWidth={INK} />
        <path d="M176 34h36M176 44h36M176 54h22" stroke="currentColor" strokeWidth="3.4" strokeLinecap="round" />
      </g>
    </g>
  )
}

export default function Ally({ station = 'paste', mood = 'idle', progress = 0, className = '' }) {
  const [reaction, setReaction] = useState(mood)
  const seen = useRef(mood)

  useEffect(() => {
    if (mood === seen.current) return
    seen.current = mood
    if (mood === 'idle') return
    setReaction(mood)
    const timer = window.setTimeout(() => setReaction('idle'), 1100)
    return () => window.clearTimeout(timer)
  }, [mood])

  const fill = Math.max(0, Math.min(1, progress))

  return (
    <span className={`ally-figure ally--${station}${className ? ` ${className}` : ''}`} data-mood={reaction} aria-hidden="true">
      <svg viewBox="-90 -6 340 250" className="ally-svg" focusable="false">
        <g className="a-body">
          <Prop station={station} />
          <path d={BODY} fill="var(--paper)" />
          <path d={SOLID} fill="none" stroke="currentColor" strokeWidth={INK} strokeLinecap="round" />
          <path d={DASH} fill="none" stroke="currentColor" strokeWidth={INK} strokeLinecap="round" strokeDasharray="13 12" />
          <path
            className="a-fill"
            d={DASH}
            pathLength="100"
            fill="none"
            stroke="currentColor"
            strokeWidth={INK}
            strokeLinecap="round"
            style={{ strokeDashoffset: 100 - fill * 100 }}
          />
          <path
            d="M68 196 C 68 208, 75 213, 82 213 C 90 213, 95 207, 95 196"
            fill="var(--paper)"
            stroke="currentColor"
            strokeWidth={INK}
            strokeLinecap="round"
          />
          <path
            d="M108 196 C 108 207, 113 213, 121 213 C 128 213, 135 208, 135 196"
            fill="var(--paper)"
            stroke="currentColor"
            strokeWidth={INK}
            strokeLinecap="round"
          />
          <Eyes />
        </g>
      </svg>
    </span>
  )
}
