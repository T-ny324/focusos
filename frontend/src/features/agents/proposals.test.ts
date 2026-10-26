import { describe, expect, it } from 'vitest'
import {
  payloadSource,
  proposalText,
  relativeTime,
  statusTone,
  truncate,
  withEditedText,
} from './proposals'

describe('proposalText', () => {
  it('prefers payload.text', () => {
    expect(proposalText({ payload: { text: 'Do X' }, summary: 's' })).toBe('Do X')
  })
  it('falls back to summary', () => {
    expect(proposalText({ payload: {}, summary: 's' })).toBe('s')
    expect(proposalText({ payload: { text: '  ' }, summary: 's' })).toBe('s')
    expect(proposalText({ payload: { text: 3 }, summary: 's' })).toBe('s')
  })
})

describe('withEditedText', () => {
  it('replaces only text and keeps the rest', () => {
    const p = { block_id: 4, text: 'a', minutes: 5, start_now: true, source: 'rule' }
    const out = withEditedText(p, 'b')
    expect(out).toEqual({ ...p, text: 'b' })
    expect(p.text).toBe('a')
  })
})

describe('payloadSource', () => {
  it('reads rule / llm only', () => {
    expect(payloadSource({ source: 'llm' })).toBe('llm')
    expect(payloadSource({ source: 'rule' })).toBe('rule')
    expect(payloadSource({ source: 'x' })).toBeNull()
  })
})

describe('relativeTime', () => {
  const now = new Date('2026-10-26T12:00:00Z')
  it('formats ranges', () => {
    expect(relativeTime('2026-10-26T11:59:30Z', now)).toBe('just now')
    expect(relativeTime('2026-10-26T11:57:00Z', now)).toBe('3 min ago')
    expect(relativeTime('2026-10-26T09:00:00Z', now)).toBe('3 h ago')
    expect(relativeTime('2026-10-22T12:00:00Z', now)).toBe('4 d ago')
  })
  it('uses the date when old or in the future', () => {
    expect(relativeTime('2026-08-01T12:00:00Z', now)).toBe('2026-08-01')
    expect(relativeTime('2026-10-27T12:00:00Z', now)).toBe('2026-10-27')
  })
  it('returns the input when unparsable', () => {
    expect(relativeTime('nope', now)).toBe('nope')
  })
})

describe('statusTone', () => {
  it('maps every status', () => {
    expect(statusTone('applied')).toBe('ok')
    expect(statusTone('proposed')).toBe('warn')
    expect(statusTone('accepted')).toBe('warn')
    expect(statusTone('failed')).toBe('bad')
    expect(statusTone('rejected')).toBe('muted')
  })
})

describe('truncate', () => {
  it('truncates long strings only', () => {
    expect(truncate('abc', 5)).toBe('abc')
    expect(truncate('abcdef', 4)).toBe('abc…')
  })
})
