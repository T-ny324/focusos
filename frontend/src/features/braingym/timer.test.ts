import { describe, expect, it } from 'vitest'
import { HOLD_MS, elapsedAt, initialTimer, reduceTimer } from './timer'

describe('reduceTimer', () => {
  it('goes idle → holding on keydown', () => {
    const s = reduceTimer(initialTimer, { type: 'keydown', at: 1000 })
    expect(s.phase).toBe('holding')
    expect(s.holdStartedAt).toBe(1000)
  })

  it('becomes ready only after the hold threshold', () => {
    const held = reduceTimer(initialTimer, { type: 'keydown', at: 0 })
    expect(reduceTimer(held, { type: 'tick', at: HOLD_MS - 1 }).phase).toBe('holding')
    expect(reduceTimer(held, { type: 'tick', at: HOLD_MS }).phase).toBe('ready')
  })

  it('returns to idle when released too early', () => {
    const held = reduceTimer(initialTimer, { type: 'keydown', at: 0 })
    expect(reduceTimer(held, { type: 'keyup', at: 100 })).toEqual(initialTimer)
  })

  it('starts running on release from ready', () => {
    let s = reduceTimer(initialTimer, { type: 'keydown', at: 0 })
    s = reduceTimer(s, { type: 'tick', at: 400 })
    s = reduceTimer(s, { type: 'keyup', at: 500 })
    expect(s.phase).toBe('running')
    expect(s.startedAt).toBe(500)
  })

  it('treats a late release as ready even without a tick', () => {
    const held = reduceTimer(initialTimer, { type: 'keydown', at: 0 })
    expect(reduceTimer(held, { type: 'keyup', at: 350 }).phase).toBe('running')
  })

  it('stops on keydown while running and records the elapsed time', () => {
    let s = reduceTimer(initialTimer, { type: 'keydown', at: 0 })
    s = reduceTimer(s, { type: 'keyup', at: 400 })
    s = reduceTimer(s, { type: 'keydown', at: 12_740 })
    expect(s.phase).toBe('stopped')
    expect(s.elapsedMs).toBe(12_340)
    // the matching keyup does nothing
    expect(reduceTimer(s, { type: 'keyup', at: 12_800 })).toEqual(s)
  })

  it('can start another hold from stopped, and resets', () => {
    const stopped = { ...initialTimer, phase: 'stopped' as const, elapsedMs: 5000 }
    expect(reduceTimer(stopped, { type: 'keydown', at: 9 }).phase).toBe('holding')
    expect(reduceTimer(stopped, { type: 'reset' })).toEqual(initialTimer)
  })

  it('ignores ticks while idle or running', () => {
    expect(reduceTimer(initialTimer, { type: 'tick', at: 9999 })).toEqual(initialTimer)
  })
})

describe('elapsedAt', () => {
  it('is live while running, frozen when stopped, zero otherwise', () => {
    const running = { ...initialTimer, phase: 'running' as const, startedAt: 1000 }
    expect(elapsedAt(running, 3500)).toBe(2500)
    expect(elapsedAt({ ...initialTimer, phase: 'stopped', elapsedMs: 777 }, 99999)).toBe(777)
    expect(elapsedAt(initialTimer, 5)).toBe(0)
    expect(elapsedAt({ ...initialTimer, phase: 'holding', holdStartedAt: 0 }, 5)).toBe(0)
  })
})
