import { describe, expect, it } from 'vitest'
import {
  deadlineLabel,
  isSentStage,
  emptyForm,
  formFrom,
  nextStage,
  sortApplications,
  toPatch,
  updatedLabel,
} from './pipeline'
import type { ApplicationOut } from './types'

function app(over: Partial<ApplicationOut> = {}): ApplicationOut {
  return {
    id: 1,
    company: 'Acme',
    role: 'Quant',
    role_type: 'quant_trader',
    stage: 'applied',
    next_action: null,
    deadline: null,
    url: null,
    priority: 2,
    notes: null,
    applied_day: null,
    created_at: '2026-10-01T10:00:00Z',
    updated_at: '2026-10-01T10:00:00Z',
    ...over,
  }
}

describe('nextStage', () => {
  it('moves forward and back', () => {
    expect(nextStage('applied', 'next')).toBe('online_test')
    expect(nextStage('applied', 'prev')).toBe('to_apply')
  })
  it('clamps at the ends', () => {
    expect(nextStage('researching', 'prev')).toBe('researching')
    expect(nextStage('offer', 'next')).toBe('offer')
  })
  it('treats rejected and withdrawn as terminal', () => {
    expect(nextStage('rejected', 'next')).toBe('rejected')
    expect(nextStage('withdrawn', 'prev')).toBe('withdrawn')
  })
})

describe('deadlineLabel', () => {
  it('formats relative deadlines', () => {
    expect(deadlineLabel('2026-10-31', '2026-10-28').text).toBe('in 3 d')
    expect(deadlineLabel('2026-10-28', '2026-10-28').text).toBe('today')
    const late = deadlineLabel('2026-10-26', '2026-10-28')
    expect(late).toEqual({ text: '2 d overdue', overdue: true, soon: false })
  })
  it('shows sent stages as closed, never overdue', () => {
    for (const stage of ['applied', 'online_test', 'interview', 'final', 'offer'] as const) {
      expect(deadlineLabel('2026-10-26', '2026-10-28', stage)).toEqual({
        text: 'closed 26 Oct',
        overdue: false,
        soon: false,
      })
    }
    expect(deadlineLabel('2026-11-05', '2026-10-28', 'applied').text).toBe('closed 5 Nov')
    expect(deadlineLabel('2026-10-26', '2026-10-28', 'to_apply').overdue).toBe(true)
    expect(deadlineLabel(null, '2026-10-28', 'applied').text).toBe('—')
  })
  it('handles none and month boundaries', () => {
    expect(deadlineLabel(null, '2026-10-28').text).toBe('—')
    expect(deadlineLabel('2026-11-02', '2026-10-30').text).toBe('in 3 d')
  })
})

describe('isSentStage', () => {
  it('is true from applied onwards', () => {
    expect(isSentStage('applied')).toBe(true)
    expect(isSentStage('offer')).toBe(true)
    expect(isSentStage('to_apply')).toBe(false)
    expect(isSentStage('rejected')).toBe(false)
  })
})

describe('updatedLabel', () => {
  it('counts calendar days', () => {
    const now = new Date(2026, 9, 28, 12)
    expect(updatedLabel(new Date(2026, 9, 28, 1).toISOString(), now)).toBe('today')
    expect(updatedLabel(new Date(2026, 9, 25, 23).toISOString(), now)).toBe('3 d ago')
  })
})

describe('sortApplications', () => {
  it('orders by priority, deadline (nulls last), then newest update', () => {
    const rows = [
      app({ id: 1, priority: 2, deadline: null }),
      app({ id: 2, priority: 1, deadline: '2026-11-05' }),
      app({ id: 3, priority: 2, deadline: '2026-11-01' }),
      app({ id: 4, priority: 1, deadline: '2026-11-05', updated_at: '2026-10-05T10:00:00Z' }),
      app({ id: 5, priority: 1, deadline: null }),
    ]
    expect(sortApplications(rows).map((r) => r.id)).toEqual([4, 2, 5, 3, 1])
  })
  it('does not mutate its input', () => {
    const rows = [app({ id: 1, priority: 3 }), app({ id: 2, priority: 1 })]
    sortApplications(rows)
    expect(rows[0].id).toBe(1)
  })
})

describe('toPatch', () => {
  it('is empty when nothing changed', () => {
    const o = app({ next_action: 'Email', deadline: '2026-11-01' })
    expect(toPatch(formFrom(o), o)).toEqual({})
  })
  it('sends only changed fields', () => {
    const o = app()
    const f = { ...formFrom(o), stage: 'interview' as const, company: ' Beta ' }
    expect(toPatch(f, o)).toEqual({ stage: 'interview', company: 'Beta' })
  })
  it('sends "" for cleared optional fields', () => {
    const o = app({ next_action: 'Email', deadline: '2026-11-01', url: 'https://x', notes: 'n' })
    const f = { ...formFrom(o), next_action: '', deadline: '', url: ' ', notes: '' }
    expect(toPatch(f, o)).toEqual({ next_action: '', deadline: '', url: '', notes: '' })
  })
  it('does not send "" for fields that were already empty', () => {
    const o = app()
    expect(toPatch({ ...emptyForm(), ...formFrom(o) }, o)).toEqual({})
  })
})
