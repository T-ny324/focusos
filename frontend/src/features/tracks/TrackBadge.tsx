import { useTracks } from './api'
import { tierDotClass } from './progress'
import type { Track } from './types'

/**
 * Colour dot + track name. Pass `tracks` when you already hold them (no extra query); otherwise
 * the badge reads the shared tracks query (including inactive tracks). Unknown keys fall back to
 * the key itself in monospace.
 */
export function TrackBadge({
  trackKey,
  tracks,
  className = '',
}: {
  trackKey: string
  tracks?: Track[]
  className?: string
}) {
  const fallback = useTracks(true, { enabled: tracks === undefined })
  const track = (tracks ?? fallback.data)?.find((t) => t.key === trackKey)
  const dotClass = track ? (track.color ? '' : tierDotClass(track.tier)) : 'bg-muted'
  return (
    <span
      className={`inline-flex min-w-0 items-center gap-1.5 text-xs ${className}`}
      title={track ? `${track.key} · tier ${track.tier}` : trackKey}
    >
      <span
        className={`inline-block h-2 w-2 shrink-0 rounded-full ${dotClass}`}
        style={track?.color ? { backgroundColor: track.color } : undefined}
      />
      <span className={track ? 'truncate' : 'truncate font-mono text-muted'}>
        {track?.name ?? trackKey}
      </span>
    </span>
  )
}
