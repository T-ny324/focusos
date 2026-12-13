import { describe, expect, it } from 'vitest'
import { createWakeLockManager, type DocumentLike, type NavigatorLike } from './wakeLock'

function fakes(opts: { reject?: boolean; supported?: boolean } = {}) {
  const state = { requests: 0, released: 0, visibility: 'visible' }
  const listeners = new Set<() => void>()
  const nav: NavigatorLike =
    opts.supported === false
      ? {}
      : {
          wakeLock: {
            request: async () => {
              state.requests++
              if (opts.reject) throw new Error('NotAllowedError')
              return {
                release: async () => {
                  state.released++
                },
              }
            },
          },
        }
  const doc: DocumentLike = {
    get visibilityState() {
      return state.visibility
    },
    addEventListener: (_t, l) => void listeners.add(l),
    removeEventListener: (_t, l) => void listeners.delete(l),
  }
  const fire = () => listeners.forEach((l) => l())
  return { state, nav, doc, fire, listeners }
}
const flush = () => new Promise((r) => setTimeout(r, 0))

describe('wake lock manager', () => {
  it('acquires on start and releases on stop', async () => {
    const f = fakes()
    const m = createWakeLockManager(f.nav, f.doc)
    m.start()
    await flush()
    expect(f.state.requests).toBe(1)
    m.stop()
    expect(f.state.released).toBe(1)
    expect(f.listeners.size).toBe(0)
  })

  it('re-acquires when the page becomes visible again', async () => {
    const f = fakes()
    const m = createWakeLockManager(f.nav, f.doc)
    m.start()
    await flush()
    // the browser drops the lock when hidden; simulate by a manager that lost its sentinel
    f.state.visibility = 'hidden'
    f.fire()
    await flush()
    expect(f.state.requests).toBe(1)
    m.stop()
    const g = fakes()
    g.state.visibility = 'hidden'
    const n = createWakeLockManager(g.nav, g.doc)
    n.start()
    await flush()
    expect(g.state.requests).toBe(0)
    g.state.visibility = 'visible'
    g.fire()
    await flush()
    expect(g.state.requests).toBe(1)
    n.stop()
  })

  it('does not request twice while one is held', async () => {
    const f = fakes()
    const m = createWakeLockManager(f.nav, f.doc)
    m.start()
    await flush()
    f.fire()
    await flush()
    expect(f.state.requests).toBe(1)
    m.stop()
  })

  it('is silent when unsupported or rejected', async () => {
    for (const opts of [{ supported: false }, { reject: true }]) {
      const f = fakes(opts)
      const m = createWakeLockManager(f.nav, f.doc)
      m.start()
      await flush()
      expect(() => m.stop()).not.toThrow()
    }
  })

  it('releases a lock granted after stop', async () => {
    const f = fakes()
    const m = createWakeLockManager(f.nav, f.doc)
    m.start()
    m.stop()
    await flush()
    expect(f.state.released).toBe(1)
  })
})
