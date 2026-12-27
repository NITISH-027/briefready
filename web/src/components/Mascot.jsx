/* The BriefReady mascot. A cream blob whose left side is whole and whose right
   side is still dashed, with two chunks missing: the checklist itself, most of
   it not filled in yet. Inline SVG so it inherits ink and stays sharp, with no
   raster asset.

   Variants:
     standing  full body, two feet, two stub arms
     peek      head and two hands over a bottom edge (the card border is the edge)
     filled    peek, with the missing chunk filled in and two motion ticks

   Motion states, all CSS, no dependency:
     idle      breathing
     thinking  squashing, three dots above the head
     success   the dashed edge fills in from the top down

   The fill is a solid copy of the dashed path laid on top, with pathLength
   normalised to 100 so one dasharray hides it in any pose. */

function Eyes({ y, gap, rx, ry }) {
  return (
    <g>
      <ellipse cx={100 - gap} cy={y} rx={rx} ry={ry} fill="currentColor" />
      <ellipse cx={100 + gap} cy={y} rx={rx} ry={ry} fill="currentColor" />
      <circle cx={100 - gap - 4} cy={y - 5} r="2.6" fill="var(--card)" />
      <circle cx={100 + gap - 4} cy={y - 5} r="2.6" fill="var(--card)" />
    </g>
  )
}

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

function EdgeFill({ d, sw }) {
  return (
    <path
      className="momo-fill"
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

export default function Mascot({ variant = 'standing', state = 'idle', className = '', label }) {
  const peek = variant === 'peek' || variant === 'filled'
  const filled = variant === 'filled'

  return (
    <svg
      className={`mascot mascot-${variant}${className ? ` ${className}` : ''}`}
      data-state={state}
      viewBox={peek ? '0 0 200 120' : '0 0 200 220'}
      role={label ? 'img' : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : 'true'}
      focusable="false"
    >
      <g className="momo-body">
        {peek ? (
          <g>
            <path d={PEEK_FILL} fill="var(--card)" />
            <path d={PEEK_SOLID} fill="none" stroke="currentColor" strokeWidth="6" strokeLinecap="round" />
            <path
              d={PEEK_DASH}
              fill="none"
              stroke="currentColor"
              strokeWidth="6"
              strokeLinecap="round"
              strokeDasharray={filled ? undefined : '11 10'}
            />
            <EdgeFill d={PEEK_DASH} sw="6" />
            <ellipse cx="44" cy="104" rx="15" ry="11" fill="var(--card)" stroke="currentColor" strokeWidth="6" />
            <ellipse cx="172" cy="104" rx="15" ry="11" fill="var(--card)" stroke="currentColor" strokeWidth="6" />
            <Eyes y="72" gap="20" rx="9" ry="11" />
            {filled ? (
              <g stroke="currentColor" strokeWidth="5" strokeLinecap="round">
                <path d="M180 50l14-12" />
                <path d="M186 72l16-4" />
              </g>
            ) : null}
          </g>
        ) : (
          <g>
            <path d={STANDING_FILL} fill="var(--card)" />
            <path d={STANDING_SOLID} fill="none" stroke="currentColor" strokeWidth="6.5" strokeLinecap="round" />
            <path
              d={STANDING_DASH}
              fill="none"
              stroke="currentColor"
              strokeWidth="6.5"
              strokeLinecap="round"
              strokeDasharray="13 12"
            />
            <EdgeFill d={STANDING_DASH} sw="6.5" />
            <path
              d="M68 196 C 68 208, 75 213, 82 213 C 90 213, 95 207, 95 196"
              fill="var(--card)"
              stroke="currentColor"
              strokeWidth="6.5"
              strokeLinecap="round"
            />
            <path
              d="M108 196 C 108 207, 113 213, 121 213 C 128 213, 135 208, 135 196"
              fill="var(--card)"
              stroke="currentColor"
              strokeWidth="6.5"
              strokeLinecap="round"
            />
            <ellipse cx="24" cy="150" rx="12" ry="9" fill="var(--card)" stroke="currentColor" strokeWidth="6.5" />
            <ellipse cx="168" cy="112" rx="11" ry="8.5" fill="var(--card)" stroke="currentColor" strokeWidth="6.5" />
            <Eyes y="98" gap="26" rx="10" ry="12.5" />
          </g>
        )}
        {peek ? null : <Dots />}
      </g>
    </svg>
  )
}
