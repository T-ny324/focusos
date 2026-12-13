import { beforeEach, describe, expect, it, vi } from 'vitest'
import { HotkeyRegistry, normalizeKey, parseCombo } from './hotkeys'

function key(
  k: string,
  extra: Partial<KeyboardEvent> = {},
  target: EventTarget | null = null,
): KeyboardEvent {
  return {
    key: k,
    metaKey: false,
    ctrlKey: false,
    altKey: false,
    shiftKey: false,
    repeat: false,
    target,
    preventDefault: () => undefined,
    ...extra,
  } as unknown as KeyboardEvent
}

describe('parseCombo / normalizeKey', () => {
  it('splits sequences and lower-cases', () => {
    expect(parseCombo('G T')).toEqual(['g', 't'])
    expect(parseCombo('mod+k')).toEqual(['mod+k'])
  })
  it('normalises printable keys and modifiers', () => {
    expect(normalizeKey(key('S'))).toBe('s')
    expect(normalizeKey(key('?', { shiftKey: true }))).toBe('?')
    expect(normalizeKey(key(' '))).toBe('space')
    expect(normalizeKey(key('Escape'))).toBe('esc')
    expect(normalizeKey(key('Enter', { shiftKey: true }))).toBe('shift+enter')
  })
})

describe('HotkeyRegistry', () => {
  let reg: HotkeyRegistry
  beforeEach(() => {
    reg = new HotkeyRegistry()
    vi.useFakeTimers()
  })

  it('fires single-key bindings', () => {
    const fn = vi.fn()
    reg.register({ combo: 's', description: 'start', handler: fn })
    expect(reg.handle(key('s'))).toBe(true)
    expect(fn).toHaveBeenCalledTimes(1)
    expect(reg.handle(key('x'))).toBe(false)
  })

  it('supports two-key sequences with a timeout', () => {
    const fn = vi.fn()
    reg.register({ combo: 'g t', description: 'go today', handler: fn })
    expect(reg.handle(key('g'))).toBe(true) // buffered prefix
    expect(reg.handle(key('t'))).toBe(true)
    expect(fn).toHaveBeenCalledTimes(1)
    reg.handle(key('g'))
    vi.advanceTimersByTime(1000)
    expect(reg.handle(key('t'))).toBe(false)
    expect(fn).toHaveBeenCalledTimes(1)
  })

  it('latest registration wins (page overrides shell)', () => {
    const shell = vi.fn()
    const page = vi.fn()
    reg.register({ combo: 's', description: 'shell', handler: shell })
    const off = reg.register({ combo: 's', description: 'page', handler: page })
    reg.handle(key('s'))
    expect(page).toHaveBeenCalledTimes(1)
    expect(shell).not.toHaveBeenCalled()
    off()
    reg.handle(key('s'))
    expect(shell).toHaveBeenCalledTimes(1)
  })

  it('ignores single keys while typing unless whileTyping, but allows modifier combos', () => {
    const plain = vi.fn()
    const esc = vi.fn()
    const combo = vi.fn()
    reg.register({ combo: 'd', description: 'distraction', handler: plain })
    reg.register({ combo: 'esc', description: 'close', handler: esc, whileTyping: true })
    reg.register({ combo: 'mod+enter', description: 'submit', handler: combo })
    const input = { tagName: 'INPUT' } as unknown as EventTarget
    expect(reg.handle(key('d', {}, input))).toBe(false)
    expect(plain).not.toHaveBeenCalled()
    expect(reg.handle(key('Escape', {}, input))).toBe(true)
    expect(esc).toHaveBeenCalledTimes(1)
    expect(reg.handle(key('Enter', { ctrlKey: true, metaKey: true }, input))).toBe(true)
    expect(combo).toHaveBeenCalledTimes(1)
  })

  it('suppresses global bindings while a modal is open; modal bindings still fire', () => {
    const global = vi.fn()
    const modal = vi.fn()
    reg.register({ combo: 's', description: 'start', handler: global })
    reg.register({ combo: 'esc', description: 'close', handler: modal, scope: 'modal' })
    reg.pushModal()
    expect(reg.modalDepth).toBe(1)
    expect(reg.handle(key('s'))).toBe(false)
    expect(global).not.toHaveBeenCalled()
    expect(reg.handle(key('Escape'))).toBe(true)
    expect(modal).toHaveBeenCalledTimes(1)
    reg.popModal()
    expect(reg.modalDepth).toBe(0)
    expect(reg.handle(key('s'))).toBe(true)
    expect(global).toHaveBeenCalledTimes(1)
  })

  it('nested modals need matching pops and never go negative', () => {
    reg.pushModal()
    reg.pushModal()
    reg.popModal()
    expect(reg.modalDepth).toBe(1)
    reg.popModal()
    reg.popModal()
    expect(reg.modalDepth).toBe(0)
  })

  it('does not buffer a global sequence prefix while a modal is open', () => {
    const fn = vi.fn()
    reg.register({ combo: 'g t', description: 'go', handler: fn })
    reg.pushModal()
    expect(reg.handle(key('g'))).toBe(false)
    reg.popModal()
  })
})

describe('HotkeyRegistry.trigger', () => {
  it('runs the latest binding for a combo, optionally within a group', () => {
    const reg = new HotkeyRegistry()
    const shell = vi.fn()
    const page = vi.fn()
    reg.register({ combo: 'k', description: 'skip', handler: shell, group: 'Planner' })
    reg.register({ combo: 'k', description: 'prev', handler: page, group: 'Agents' })
    expect(reg.trigger('k', 'Planner')).toBe(true)
    expect(shell).toHaveBeenCalledTimes(1)
    expect(page).not.toHaveBeenCalled()
    expect(reg.trigger('k')).toBe(true)
    expect(page).toHaveBeenCalledTimes(1)
    expect(reg.trigger('x')).toBe(false)
  })
})

describe('HotkeyRegistry.trigger and modals', () => {
  it('skips global bindings while a modal is open, as a key press would', () => {
    const reg = new HotkeyRegistry()
    const quickLog = vi.fn()
    const help = vi.fn()
    reg.register({ combo: 'q', description: 'log', handler: quickLog, group: 'Practice' })
    reg.register({ combo: '?', description: 'help', handler: help, group: 'Shell', scope: 'modal' })
    reg.pushModal()
    expect(reg.trigger('q', 'Practice')).toBe(false)
    expect(quickLog).not.toHaveBeenCalled()
    expect(reg.trigger('?', 'Shell')).toBe(true)
    expect(help).toHaveBeenCalledTimes(1)
    reg.popModal()
    expect(reg.trigger('q', 'Practice')).toBe(true)
    expect(quickLog).toHaveBeenCalledTimes(1)
  })

  it('does nothing for a binding that was unregistered (disabled)', () => {
    const reg = new HotkeyRegistry()
    const skip = vi.fn()
    const off = reg.register({ combo: 'k', description: 'skip', handler: skip, group: 'Planner' })
    off()
    expect(reg.trigger('k', 'Planner')).toBe(false)
    expect(skip).not.toHaveBeenCalled()
  })
})
