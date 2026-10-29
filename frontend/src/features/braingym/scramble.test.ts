import { describe, expect, it } from 'vitest'
import { axisOf, generateScramble } from './scramble'

function seeded(seed: number): () => number {
  let s = seed
  return () => {
    s = (s * 1664525 + 1013904223) % 4294967296
    return s / 4294967296
  }
}

describe('generateScramble', () => {
  it('has 20 well-formed moves', () => {
    for (let i = 0; i < 200; i++) {
      const moves = generateScramble(seeded(i + 1)).split(' ')
      expect(moves).toHaveLength(20)
      for (const m of moves) expect(m).toMatch(/^[RLUDFB](['2])?$/)
    }
  })

  it('never repeats a face or uses one axis three times in a row', () => {
    for (let i = 0; i < 500; i++) {
      const faces = generateScramble(seeded(i + 7))
        .split(' ')
        .map((m) => m[0])
      for (let j = 1; j < faces.length; j++) expect(faces[j]).not.toBe(faces[j - 1])
      for (let j = 2; j < faces.length; j++) {
        const same =
          axisOf(faces[j]) === axisOf(faces[j - 1]) && axisOf(faces[j]) === axisOf(faces[j - 2])
        expect(same).toBe(false)
      }
    }
  })

  it('works with Math.random and a custom length', () => {
    expect(generateScramble(Math.random, 5).split(' ')).toHaveLength(5)
  })
})
