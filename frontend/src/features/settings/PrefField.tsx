/**
 * Inputs that save themselves: edit freely, commit on blur or Enter, Esc reverts. Each field owns a
 * draft only while editing, so the saved value (from the prefs query) is the single source of truth.
 */
import {
  useRef,
  useState,
  type InputHTMLAttributes,
  type KeyboardEvent,
  type ReactNode,
} from 'react'
import { Field, Input, useToast } from '@/components/ui'

type NativeInputProps = Omit<
  InputHTMLAttributes<HTMLInputElement>,
  'value' | 'defaultValue' | 'onChange' | 'onBlur' | 'onKeyDown' | 'type'
>

interface CommitInputProps extends NativeInputProps {
  /** Saved value, as displayed. */
  value: string
  type?: 'text' | 'time' | 'number'
  /** Called with the draft on blur/Enter when it differs from the saved value. Return false to reject. */
  onCommit: (draft: string) => boolean
}

export function CommitInput({ value, onCommit, type = 'text', ...rest }: CommitInputProps) {
  const [draft, setDraft] = useState<string | null>(null)
  // Last draft handed to onCommit during this editing session, so Enter followed by Tab sends one PUT.
  const sent = useRef<string | null>(null)

  const commit = (current: string): void => {
    const baseline = sent.current ?? value
    if (current === baseline) return
    if (onCommit(current)) sent.current = current
    else setDraft(null)
  }

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      commit(e.currentTarget.value)
    } else if (e.key === 'Escape') {
      e.preventDefault()
      setDraft(null)
      sent.current = null
      e.currentTarget.blur()
    }
  }

  return (
    <Input
      type={type}
      value={draft ?? value}
      onChange={(e) => setDraft(e.target.value)}
      onKeyDown={onKeyDown}
      onBlur={(e) => {
        commit(e.currentTarget.value)
        setDraft(null)
        sent.current = null
      }}
      {...rest}
    />
  )
}

export function TimeField({
  label,
  value,
  onCommit,
  hint,
}: {
  label: ReactNode
  value: string
  onCommit: (value: string) => void
  hint?: ReactNode
}) {
  const { toast } = useToast()
  return (
    <Field label={label} hint={hint}>
      <CommitInput
        type="time"
        value={value}
        onCommit={(draft) => {
          if (!/^\d{2}:\d{2}$/.test(draft)) {
            toast('Enter a time as HH:MM', 'error')
            return false
          }
          onCommit(draft)
          return true
        }}
      />
    </Field>
  )
}

export function NumberField({
  label,
  value,
  onCommit,
  min,
  max,
  step = 1,
  hint,
  className = '',
}: {
  label: ReactNode
  /** Saved value in display units (the caller converts, e.g. hours ↔ minutes). */
  value: number
  onCommit: (value: number) => void
  min: number
  max: number
  step?: number
  hint?: ReactNode
  className?: string
}) {
  const { toast } = useToast()
  return (
    <Field label={label} hint={hint} className={className}>
      <CommitInput
        type="number"
        inputMode="decimal"
        min={min}
        max={max}
        step={step}
        value={String(value)}
        onCommit={(draft) => {
          const n = Number(draft)
          if (draft.trim() === '' || !Number.isFinite(n) || n < min || n > max) {
            toast(`Enter a number between ${min} and ${max}`, 'error')
            return false
          }
          onCommit(n)
          return true
        }}
      />
    </Field>
  )
}

/** Label + control for things that are not a single input (Segmented, groups of buttons). */
export function Labelled({
  label,
  hint,
  children,
  className = '',
}: {
  label: ReactNode
  hint?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <div className={className}>
      <span className="mb-1 block text-xs font-medium text-muted">{label}</span>
      {children}
      {hint ? <span className="mt-1 block text-xs text-muted">{hint}</span> : null}
    </div>
  )
}
