import { useRef, useState, type KeyboardEvent } from 'react'
import { inputClass } from '@/components/ui'
import { addTopics } from './topics'

export interface TagInputProps {
  id?: string
  tags: string[]
  onTagsChange: (tags: string[]) => void
  /** The text being typed (controlled so the form can flush it on submit). */
  query: string
  onQueryChange: (query: string) => void
  /** Autocomplete for the current query (shown while typing). */
  suggestions: readonly string[]
  /** Shown while the query is empty, e.g. recent topics. */
  quickChips: readonly string[]
  placeholder?: string
}

/**
 * Keyboard-first tag input. Enter or comma adds the typed tag (normalised to lower-kebab);
 * Backspace on empty text removes the last tag; Tab or ↓ then Enter accepts a suggestion;
 * Enter on empty text falls through so the surrounding form submits.
 */
export function TagInput({
  id,
  tags,
  onTagsChange,
  query,
  onQueryChange,
  suggestions,
  quickChips,
  placeholder,
}: TagInputProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [highlight, setHighlight] = useState(-1)

  const typing = query.trim().length > 0
  const chips = (typing ? suggestions : quickChips).filter((c) => !tags.includes(c)).slice(0, 12)
  const active = highlight >= 0 && highlight < chips.length ? highlight : -1

  function add(raw: string) {
    const next = addTopics(tags, raw)
    if (next !== tags) onTagsChange(next)
    onQueryChange('')
    setHighlight(-1)
  }
  function remove(tag: string) {
    onTagsChange(tags.filter((t) => t !== tag))
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    switch (e.key) {
      case 'Enter':
        if (active >= 0) {
          e.preventDefault()
          add(chips[active])
        } else if (typing) {
          e.preventDefault()
          add(query)
        }
        // Empty: let the form submit.
        return
      case ',':
        e.preventDefault()
        if (typing) add(query)
        return
      case 'Tab':
        if (!typing) return
        if (chips.length > 0) {
          e.preventDefault()
          add(chips[Math.max(active, 0)])
        } else {
          add(query) // keep the typed tag, let focus move on
        }
        return
      case 'ArrowDown':
        if (chips.length > 0) {
          e.preventDefault()
          setHighlight(Math.min(chips.length - 1, active + 1))
        }
        return
      case 'ArrowUp':
        if (active >= 0) {
          e.preventDefault()
          setHighlight(active - 1)
        }
        return
      case 'Backspace':
        if (!query && tags.length > 0) {
          e.preventDefault()
          remove(tags[tags.length - 1])
        }
        return
      default:
        return
    }
  }

  return (
    <div>
      <div
        className={`${inputClass} flex min-h-[2.1rem] flex-wrap items-center gap-1 py-1 focus-within:border-accent`}
        onClick={() => inputRef.current?.focus()}
      >
        {tags.map((t) => (
          <span
            key={t}
            className="inline-flex items-center gap-1 rounded bg-panel px-1.5 py-0.5 text-xs text-fg"
          >
            {t}
            <button
              type="button"
              tabIndex={-1}
              aria-label={`Remove ${t}`}
              className="text-muted hover:text-bad pointer-coarse:px-2 pointer-coarse:text-base"
              onClick={(e) => {
                e.stopPropagation()
                remove(t)
              }}
            >
              ×
            </button>
          </span>
        ))}
        <input
          ref={inputRef}
          id={id}
          value={query}
          onChange={(e) => {
            onQueryChange(e.target.value)
            setHighlight(-1)
          }}
          onKeyDown={onKeyDown}
          placeholder={tags.length > 0 ? '' : placeholder}
          autoComplete="off"
          className="min-w-[8rem] flex-1 bg-transparent text-sm outline-none placeholder:text-muted/70"
        />
      </div>
      {chips.length > 0 ? (
        <div className="mt-1 flex flex-wrap gap-1" aria-label="Topic suggestions">
          {chips.map((c, i) => (
            <button
              key={c}
              type="button"
              tabIndex={-1}
              onMouseDown={(e) => e.preventDefault()} // keep focus in the input
              onClick={() => add(c)}
              className={`rounded border px-1.5 py-0.5 text-xs transition pointer-coarse:px-2.5 pointer-coarse:py-2 ${
                i === active ? 'border-accent text-fg' : 'border-border text-muted hover:text-fg'
              }`}
            >
              {c}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  )
}
