import { describe, expect, it } from 'vitest'
import { applyTheme, isTheme } from './theme'

function fakeRoot() {
  const classes = new Set<string>()
  return {
    classes,
    classList: {
      toggle(token: string, force?: boolean) {
        const on = force ?? !classes.has(token)
        if (on) classes.add(token)
        else classes.delete(token)
        return on
      },
    },
  }
}

describe('applyTheme', () => {
  it('adds the light class for light and removes it for dark', () => {
    const root = fakeRoot()
    applyTheme('light', root)
    expect(root.classes.has('light')).toBe(true)
    applyTheme('dark', root)
    expect(root.classes.has('light')).toBe(false)
  })
  it('is idempotent', () => {
    const root = fakeRoot()
    applyTheme('light', root)
    applyTheme('light', root)
    expect([...root.classes]).toEqual(['light'])
    applyTheme('dark', root)
    applyTheme('dark', root)
    expect([...root.classes]).toEqual([])
  })
  it('does nothing without a document (node)', () => {
    expect(() => applyTheme('light')).not.toThrow()
  })
})

describe('isTheme', () => {
  it('accepts only dark and light', () => {
    expect(isTheme('dark')).toBe(true)
    expect(isTheme('light')).toBe(true)
    expect(isTheme('auto')).toBe(false)
    expect(isTheme(undefined)).toBe(false)
  })
})
