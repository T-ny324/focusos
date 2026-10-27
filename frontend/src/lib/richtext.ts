/**
 * Minimal inline markup for free-text notes (insights, lessons): LaTeX maths and code spans.
 *
 *   $x$        inline maths  (opener not followed by whitespace, closer not preceded by it,
 *                             closer not followed by a digit — so "$5 and $10" stays literal)
 *   $$x$$      display maths (may span lines)
 *   `code`     inline code   (no maths parsing inside; single line)
 *   \$         literal dollar sign
 *
 * Anything unterminated is left as plain text. Pure logic, no DOM: rendering lives in
 * `components/ui/MathText.tsx`.
 */

export type Segment =
  | { type: 'text'; value: string }
  | { type: 'code'; value: string }
  | { type: 'math'; value: string; display: boolean }

const WS = /\s/
const DIGIT = /[0-9]/

/** True when the text contains anything `parseRichText` would turn into maths or code. */
export function hasRichMarkup(src: string): boolean {
  return parseRichText(src).some((s) => s.type !== 'text')
}

export function parseRichText(src: string): Segment[] {
  const out: Segment[] = []
  let text = ''
  const flush = () => {
    if (text) out.push({ type: 'text', value: text })
    text = ''
  }

  let i = 0
  while (i < src.length) {
    const ch = src[i]

    if (ch === '\\' && src[i + 1] === '$') {
      text += '$'
      i += 2
      continue
    }

    if (ch === '`') {
      const end = findClose(src, i + 1, '`', { allowNewline: false })
      if (end !== -1 && end > i + 1) {
        flush()
        out.push({ type: 'code', value: src.slice(i + 1, end) })
        i = end + 1
        continue
      }
      text += ch
      i += 1
      continue
    }

    if (ch === '$' && src[i + 1] === '$') {
      const end = src.indexOf('$$', i + 2)
      if (end !== -1 && src.slice(i + 2, end).trim()) {
        flush()
        out.push({ type: 'math', value: src.slice(i + 2, end).trim(), display: true })
        i = end + 2
        continue
      }
      text += '$$'
      i += 2
      continue
    }

    if (ch === '$') {
      const end = inlineMathEnd(src, i)
      if (end !== -1) {
        flush()
        out.push({ type: 'math', value: src.slice(i + 1, end), display: false })
        i = end + 1
        continue
      }
      text += ch
      i += 1
      continue
    }

    text += ch
    i += 1
  }
  flush()
  return out
}

/** Index of the closing `$` for an inline span opening at `open`, or -1 if it is not maths. */
function inlineMathEnd(src: string, open: number): number {
  const first = src[open + 1]
  if (first === undefined || WS.test(first) || first === '$') return -1
  let j = open + 1
  while (j < src.length) {
    const c = src[j]
    if (c === '\n') return -1
    if (c === '\\') {
      j += 2
      continue
    }
    if (c === '$') {
      const prev = src[j - 1]
      const next = src[j + 1]
      if (prev !== undefined && !WS.test(prev) && (next === undefined || !DIGIT.test(next))) {
        return j
      }
      return -1
    }
    j += 1
  }
  return -1
}

function findClose(
  src: string,
  from: number,
  delim: string,
  opts: { allowNewline: boolean },
): number {
  for (let j = from; j < src.length; j += 1) {
    const c = src[j]
    if (c === '\n' && !opts.allowNewline) return -1
    if (c === delim) return j
  }
  return -1
}
