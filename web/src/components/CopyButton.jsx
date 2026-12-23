import { useEffect, useRef, useState } from 'react'
import { copyToClipboard } from '../lib/api.js'

export default function CopyButton({
  text,
  label = 'Copy',
  className = 'btn btn-ghost',
  copiedLabel = 'Copied',
  ariaLabel,
}) {
  const [state, setState] = useState('idle')
  const timer = useRef(null)

  useEffect(() => () => clearTimeout(timer.current), [])

  async function handleClick() {
    try {
      await copyToClipboard(text)
      setState('copied')
    } catch {
      setState('failed')
    }
    clearTimeout(timer.current)
    timer.current = setTimeout(() => setState('idle'), 2200)
  }

  const shown = state === 'copied' ? copiedLabel : state === 'failed' ? 'Select and copy' : label

  return (
    <button
      type="button"
      className={className}
      onClick={handleClick}
      aria-live="polite"
      aria-label={ariaLabel}
    >
      {shown}
    </button>
  )
}
