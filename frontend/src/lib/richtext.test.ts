import { describe, expect, it } from 'vitest'
import { hasRichMarkup, parseRichText } from './richtext'

describe('parseRichText', () => {
  it('returns plain text untouched', () => {
    expect(parseRichText('just words')).toEqual([{ type: 'text', value: 'just words' }])
    expect(parseRichText('')).toEqual([])
  })

  it('splits inline maths', () => {
    expect(parseRichText('let $i$ be the index')).toEqual([
      { type: 'text', value: 'let ' },
      { type: 'math', value: 'i', display: false },
      { type: 'text', value: ' be the index' },
    ])
  })

  it('splits display maths, trimmed, across lines', () => {
    expect(parseRichText('so\n$$\nE[X] = \\sum_i p_i x_i\n$$\ndone')).toEqual([
      { type: 'text', value: 'so\n' },
      { type: 'math', value: 'E[X] = \\sum_i p_i x_i', display: true },
      { type: 'text', value: '\ndone' },
    ])
  })

  it('leaves currency alone', () => {
    expect(parseRichText('cost $5 and $10 each')).toEqual([
      { type: 'text', value: 'cost $5 and $10 each' },
    ])
    expect(parseRichText('a $ b $ c')).toEqual([{ type: 'text', value: 'a $ b $ c' }])
  })

  it('leaves an unterminated opener alone', () => {
    expect(parseRichText('price is $x unknown')).toEqual([
      { type: 'text', value: 'price is $x unknown' },
    ])
    expect(parseRichText('$$ never closed')).toEqual([{ type: 'text', value: '$$ never closed' }])
    expect(parseRichText('tick ` never closed')).toEqual([
      { type: 'text', value: 'tick ` never closed' },
    ])
  })

  it('does not let inline maths span lines', () => {
    expect(parseRichText('$a\nb$')).toEqual([{ type: 'text', value: '$a\nb$' }])
  })

  it('unescapes \\$', () => {
    expect(parseRichText('costs \\$3')).toEqual([{ type: 'text', value: 'costs $3' }])
  })

  it('keeps escaped dollars inside maths', () => {
    expect(parseRichText('$\\$x$')).toEqual([{ type: 'math', value: '\\$x', display: false }])
  })

  it('splits code spans and never parses maths inside them', () => {
    expect(parseRichText('use `dp[i] = $x$` here')).toEqual([
      { type: 'text', value: 'use ' },
      { type: 'code', value: 'dp[i] = $x$' },
      { type: 'text', value: ' here' },
    ])
    expect(parseRichText('empty `` ticks')).toEqual([{ type: 'text', value: 'empty `` ticks' }])
  })

  it('handles mixed content', () => {
    expect(parseRichText('for `i` in range: $O(n^2)$ → $$\\sum_{i=1}^n i$$')).toEqual([
      { type: 'text', value: 'for ' },
      { type: 'code', value: 'i' },
      { type: 'text', value: ' in range: ' },
      { type: 'math', value: 'O(n^2)', display: false },
      { type: 'text', value: ' → ' },
      { type: 'math', value: '\\sum_{i=1}^n i', display: true },
    ])
  })
})

describe('hasRichMarkup', () => {
  it('is false for plain text and currency', () => {
    expect(hasRichMarkup('nothing here')).toBe(false)
    expect(hasRichMarkup('$5 and $10')).toBe(false)
  })
  it('is true once something would render', () => {
    expect(hasRichMarkup('$i$')).toBe(true)
    expect(hasRichMarkup('`x`')).toBe(true)
  })
})
