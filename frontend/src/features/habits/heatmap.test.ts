import { describe, expect, it } from 'vitest'
import { daysBetween, formatRate, heatmapGrid, monthLabels, weekdayIndex } from './heatmap'
import type { HeatmapCell } from './types'

/** Contiguous cells from `from` to `to` inclusive; `checkedDays` marks which are checked. */
function range(from: string, to: string, checkedDays: string[] = []): HeatmapCell[] {
  const cells: HeatmapCell[] = []
  const n = daysBetween(from, to)
  for (let i = 0; i <= n; i++) {
    const [y, m, d] = from.split('-').map(Number)
    const day = new Date(Date.UTC(y, m - 1, d + i)).toISOString().slice(0, 10)
    cells.push({ day_key: day, checked: checkedDays.includes(day) })
  }
  return cells
}

const keys = (column: (HeatmapCell | null)[]) => column.map((c) => c?.day_key ?? null)

describe('weekdayIndex / daysBetween', () => {
  it('is Monday-first and timezone-independent', () => {
    expect(weekdayIndex('2026-10-26')).toBe(0) // Monday
    expect(weekdayIndex('2026-10-25')).toBe(6) // Sunday
    expect(weekdayIndex('2026-10-29')).toBe(3) // Thursday
  })
  it('counts whole days across a month and a DST change', () => {
    expect(daysBetween('2026-10-12', '2026-10-26')).toBe(14)
    expect(daysBetween('2026-10-26', '2026-10-12')).toBe(-14)
    expect(daysBetween('2026-03-28', '2026-03-30')).toBe(2) // BST starts 2026-03-29
  })
})

describe('heatmapGrid', () => {
  it('returns no columns for no cells', () => {
    expect(heatmapGrid([])).toEqual([])
  })

  it('puts one full Monday–Sunday week in one column, Mon first', () => {
    const grid = heatmapGrid(range('2026-10-12', '2026-10-18', ['2026-10-14']))
    expect(grid).toHaveLength(1)
    expect(keys(grid[0])).toEqual([
      '2026-10-12',
      '2026-10-13',
      '2026-10-14',
      '2026-10-15',
      '2026-10-16',
      '2026-10-17',
      '2026-10-18',
    ])
    expect(grid[0][2]?.checked).toBe(true)
    expect(grid[0][0]?.checked).toBe(false)
  })

  it('pads a partial last week with trailing nulls (the backend ends the range at today)', () => {
    // Backend shape for weeks=3 on Mon 2026-10-26: Monday two weeks ago through today.
    const grid = heatmapGrid(range('2026-10-12', '2026-10-26'))
    expect(grid).toHaveLength(3)
    expect(grid[0].every((c) => c !== null)).toBe(true)
    expect(grid[1].every((c) => c !== null)).toBe(true)
    expect(keys(grid[2])).toEqual(['2026-10-26', null, null, null, null, null, null])
  })

  it('pads a partial first week with leading nulls when the range starts mid-week', () => {
    // Thu 2026-10-01 → Wed 2026-10-07
    const grid = heatmapGrid(range('2026-10-01', '2026-10-07'))
    expect(grid).toHaveLength(2)
    expect(keys(grid[0])).toEqual([
      null,
      null,
      null,
      '2026-10-01',
      '2026-10-02',
      '2026-10-03',
      '2026-10-04',
    ])
    expect(keys(grid[1])).toEqual([
      '2026-10-05',
      '2026-10-06',
      '2026-10-07',
      null,
      null,
      null,
      null,
    ])
  })

  it('handles both partial weeks at once and every slot of every column is accounted for', () => {
    // Sat 2026-09-05 → Tue 2026-10-27: 53 days, 2 leading + 5 trailing empty slots = 60 = 8.57 weeks → 9 columns
    const grid = heatmapGrid(range('2026-09-05', '2026-10-27'))
    expect(grid).toHaveLength(9)
    for (const column of grid) expect(column).toHaveLength(7)
    expect(grid.flat().filter((c) => c !== null)).toHaveLength(53)
    expect(keys(grid[0]).slice(0, 5)).toEqual([null, null, null, null, null])
    expect(keys(grid[8]).slice(2)).toEqual([null, null, null, null, null])
  })

  it('does not depend on input order', () => {
    const cells = range('2026-10-12', '2026-10-18')
    const shuffled = [cells[3], cells[0], cells[6], cells[1], cells[5], cells[2], cells[4]]
    expect(heatmapGrid(shuffled)).toEqual(heatmapGrid(cells))
  })

  it('leaves missing days as null instead of shifting later cells', () => {
    const cells = range('2026-10-12', '2026-10-18').filter((c) => c.day_key !== '2026-10-14')
    const grid = heatmapGrid(cells)
    expect(grid[0][2]).toBeNull()
    expect(grid[0][3]?.day_key).toBe('2026-10-15')
  })

  it('lays out a 26-week backend range as exactly 26 columns', () => {
    // Mon 2026-05-04 is the Monday 25 weeks (175 days) before Mon 2026-10-26.
    const grid = heatmapGrid(range('2026-05-04', '2026-10-26'))
    expect(grid).toHaveLength(26)
    expect(grid[25][0]?.day_key).toBe('2026-10-26')
  })
})

describe('monthLabels', () => {
  it('labels month changes and the first column when there is room', () => {
    // Mon 10 Aug … Mon 26 Oct: Sep first appears as a column's Monday at col 4, Oct at col 8.
    const grid = heatmapGrid(range('2026-08-10', '2026-10-26'))
    expect(monthLabels(grid)).toEqual([
      { column: 0, label: 'Aug' },
      { column: 4, label: 'Sep' },
      { column: 8, label: 'Oct' },
    ])
  })
  it('drops the first-column label when the next one would overlap it', () => {
    const grid = heatmapGrid(range('2026-09-28', '2026-10-26'))
    expect(monthLabels(grid)).toEqual([{ column: 1, label: 'Oct' }])
  })
  it('labels a single-month range once', () => {
    expect(monthLabels(heatmapGrid(range('2026-10-05', '2026-10-26')))).toEqual([
      { column: 0, label: 'Oct' },
    ])
    expect(monthLabels([])).toEqual([])
  })
})

describe('formatRate', () => {
  it('rounds to a whole percent', () => {
    expect(formatRate(0)).toBe('0%')
    expect(formatRate(0.8333)).toBe('83%')
    expect(formatRate(0.005)).toBe('1%')
    expect(formatRate(1)).toBe('100%')
  })
})
