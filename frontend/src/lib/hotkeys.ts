/**
 * Keyboard-first: a tiny global hotkey registry.
 * - Single keys ("s", "d", "?"), modifiers ("mod+k" = ⌘ on Mac / Ctrl elsewhere), sequences ("g t").
 * - Single-key bindings are ignored while typing in inputs; modifier combos still fire.
 * - `useHotkey` registers for a component's lifetime; `registry.list()` feeds the `?` help overlay.
 */
import { createContext, useContext, useEffect } from 'react'

export type HotkeyHandler = (event: KeyboardEvent) => void

export interface HotkeyBinding {
  combo: string
  description: string
  handler: HotkeyHandler
  /** Group shown in the help overlay, e.g. "Today", "Navigation". */
  group?: string
  /** Fire even while typing in an input (use sparingly, e.g. Escape). */
  whileTyping?: boolean
  /**
   * `global` bindings (the default) are suppressed while a modal is open; `modal` bindings belong to
   * the open dialog/overlay and always fire.
   */
  scope?: HotkeyScopeName
}

export type HotkeyScopeName = 'global' | 'modal'

/** Dialog wraps its children in `value="modal"` so hotkeys registered inside default to modal scope. */
export const HotkeyScope = createContext<HotkeyScopeName>('global')

const SEQUENCE_TIMEOUT_MS = 900

const KEY_ALIASES: Record<string, string> = {
  ' ': 'space',
  Escape: 'esc',
  ArrowUp: 'up',
  ArrowDown: 'down',
  ArrowLeft: 'left',
  ArrowRight: 'right',
}

export function parseCombo(combo: string): string[] {
  return combo.trim().toLowerCase().split(/\s+/)
}

export function isMac(): boolean {
  return typeof navigator !== 'undefined' && /mac|iphone|ipad/i.test(navigator.platform)
}

/** Normalise a KeyboardEvent to "mod+shift+k" style. Non-modifier keys are lower-cased. */
export function normalizeKey(
  e: Pick<KeyboardEvent, 'key' | 'metaKey' | 'ctrlKey' | 'altKey' | 'shiftKey'>,
): string {
  const parts: string[] = []
  const mod = isMac() ? e.metaKey : e.ctrlKey
  if (mod) parts.push('mod')
  if (e.altKey) parts.push('alt')
  const key = KEY_ALIASES[e.key] ?? e.key
  // Shift is implicit in printable characters like "?" — only add it for non-printable keys.
  if (e.shiftKey && key.length > 1) parts.push('shift')
  parts.push(key.length === 1 ? key.toLowerCase() : key.toLowerCase())
  return parts.join('+')
}

export function isTypingTarget(target: EventTarget | null): boolean {
  if (!target || typeof target !== 'object') return false
  const el = target as { tagName?: string; isContentEditable?: boolean }
  const tag = el.tagName?.toUpperCase()
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true
  return el.isContentEditable === true
}

export class HotkeyRegistry {
  private bindings: HotkeyBinding[] = []
  private buffer: string[] = []
  private bufferTimer: ReturnType<typeof setTimeout> | null = null
  private depth = 0

  /** Number of open modals; while > 0 only `scope: 'modal'` bindings fire. */
  get modalDepth(): number {
    return this.depth
  }

  pushModal(): void {
    this.depth += 1
    this.resetBuffer()
  }

  popModal(): void {
    this.depth = Math.max(0, this.depth - 1)
    this.resetBuffer()
  }

  register(binding: HotkeyBinding): () => void {
    this.bindings.push(binding)
    return () => {
      this.bindings = this.bindings.filter((b) => b !== binding)
    }
  }

  list(): HotkeyBinding[] {
    return [...this.bindings]
  }

  /**
   * Run the most recent binding for `combo` (restricted to `group` when given) as if it had been
   * pressed. Touch UIs use this so a button and its hotkey share one handler. Like a key press, it
   * skips global bindings while a modal is open. Returns false when nothing fired.
   */
  trigger(combo: string, group?: string): boolean {
    const want = parseCombo(combo).join(' ')
    for (let i = this.bindings.length - 1; i >= 0; i--) {
      const b = this.bindings[i]
      if (parseCombo(b.combo).join(' ') !== want) continue
      if (group !== undefined && b.group !== group) continue
      if (this.depth > 0 && b.scope !== 'modal') continue
      b.handler(syntheticKeyEvent(want))
      return true
    }
    return false
  }

  clear(): void {
    this.bindings = []
    this.resetBuffer()
  }

  private resetBuffer() {
    this.buffer = []
    if (this.bufferTimer) clearTimeout(this.bufferTimer)
    this.bufferTimer = null
  }

  /** Returns true when a binding fired (caller should preventDefault). */
  handle(e: KeyboardEvent): boolean {
    const key = normalizeKey(e)
    if (['shift', 'meta', 'control', 'alt'].includes(key)) return false
    const typing = isTypingTarget(e.target)
    const buffered = [...this.buffer, key]

    // Exact sequence match (latest binding wins so page-level overrides shell-level).
    const candidates = this.bindings.filter(
      (b) =>
        ((typing ? b.whileTyping : true) || key.includes('+')) &&
        (this.depth === 0 || b.scope === 'modal'),
    )
    for (let i = candidates.length - 1; i >= 0; i--) {
      const b = candidates[i]
      const combo = parseCombo(b.combo)
      if (combo.length === buffered.length && combo.every((k, idx) => k === buffered[idx])) {
        this.resetBuffer()
        b.handler(e)
        return true
      }
    }
    // Is this a prefix of any sequence? Keep buffering.
    const isPrefix = candidates.some((b) => {
      const combo = parseCombo(b.combo)
      return combo.length > buffered.length && buffered.every((k, idx) => combo[idx] === k)
    })
    if (isPrefix) {
      this.buffer = buffered
      if (this.bufferTimer) clearTimeout(this.bufferTimer)
      this.bufferTimer = setTimeout(() => this.resetBuffer(), SEQUENCE_TIMEOUT_MS)
      return true
    }
    this.resetBuffer()
    return false
  }
}

/** A keydown event for `trigger`; handlers only ever read `key` or call `preventDefault`. */
function syntheticKeyEvent(key: string): KeyboardEvent {
  if (typeof KeyboardEvent !== 'undefined') return new KeyboardEvent('keydown', { key })
  return { key, preventDefault: () => undefined } as unknown as KeyboardEvent
}

export const registry = new HotkeyRegistry()

let installed = false
/** Attach the registry to window once (the Layout calls this). */
export function installGlobalHotkeys(target: Window = window): () => void {
  if (installed) return () => undefined
  installed = true
  const listener = (e: KeyboardEvent) => {
    if (e.repeat) return
    if (registry.handle(e)) e.preventDefault()
  }
  target.addEventListener('keydown', listener)
  return () => {
    target.removeEventListener('keydown', listener)
    installed = false
  }
}

/** React hook: register a hotkey while the component is mounted. */
export function useHotkey(
  combo: string,
  handler: HotkeyHandler,
  description: string,
  options: {
    group?: string
    whileTyping?: boolean
    enabled?: boolean
    scope?: HotkeyScopeName
  } = {},
): void {
  const ctxScope = useContext(HotkeyScope)
  const { group, whileTyping, enabled = true, scope = ctxScope } = options
  useEffect(() => {
    if (!enabled) return
    return registry.register({ combo, description, handler, group, whileTyping, scope })
    // handler identity intentionally not tracked: re-register only when combo/enabled change
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [combo, description, group, whileTyping, enabled, scope])
}

/** Mark a modal as open for as long as `open` is true (Dialog and overlays call this). */
export function useModalDepth(open: boolean): void {
  useEffect(() => {
    if (!open) return
    registry.pushModal()
    return () => registry.popModal()
  }, [open])
}
