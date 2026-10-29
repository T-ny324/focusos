export const FACES = ['R', 'L', 'U', 'D', 'F', 'B'] as const
export type Face = (typeof FACES)[number]
const MODIFIERS = ['', "'", '2'] as const

export function axisOf(face: string): 'x' | 'y' | 'z' {
  if (face === 'R' || face === 'L') return 'x'
  if (face === 'U' || face === 'D') return 'y'
  return 'z'
}

/**
 * WCA-style random 3x3 scramble: `length` moves, never the same face twice in a row and never
 * three consecutive moves on one axis (e.g. R L R). `rng` returns [0,1) and is injectable for tests.
 */
export function generateScramble(rng: () => number = Math.random, length = 20): string {
  const moves: Face[] = []
  while (moves.length < length) {
    const face = FACES[Math.floor(rng() * FACES.length)]
    const prev = moves[moves.length - 1]
    const prev2 = moves[moves.length - 2]
    if (prev === face) continue
    if (prev && prev2 && axisOf(prev) === axisOf(prev2) && axisOf(face) === axisOf(prev)) continue
    moves.push(face)
  }
  return moves.map((f) => f + MODIFIERS[Math.floor(rng() * MODIFIERS.length)]).join(' ')
}
