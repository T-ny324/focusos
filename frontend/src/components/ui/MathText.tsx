import katex from 'katex'
import 'katex/dist/katex.min.css'
import { Fragment, useMemo } from 'react'
import { parseRichText } from '@/lib/richtext'

/**
 * Free text with `$x$` / `$$x$$` rendered by KaTeX and `code` spans in monospace
 * (syntax in `lib/richtext.ts`). Newlines are preserved. `compact` renders display maths
 * inline, for table cells and one-line summaries.
 */
export function MathText({
  text,
  compact = false,
  className = '',
}: {
  text: string
  compact?: boolean
  className?: string
}) {
  const segments = useMemo(() => parseRichText(text), [text])
  return (
    <div className={`whitespace-pre-wrap ${className}`}>
      {segments.map((s, i) => {
        if (s.type === 'text') return <Fragment key={i}>{s.value}</Fragment>
        if (s.type === 'code') {
          return (
            <code key={i} className="rounded bg-panel-2 px-1 font-mono text-[0.9em] text-fg">
              {s.value}
            </code>
          )
        }
        const html = katex.renderToString(s.value, {
          displayMode: s.display && !compact,
          throwOnError: false,
          output: 'html',
          strict: 'ignore',
        })
        // KaTeX escapes its output and `trust` is off, so \href / \url cannot inject anything.
        return <span key={i} dangerouslySetInnerHTML={{ __html: html }} />
      })}
    </div>
  )
}
