import { useLocation, useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui'
import { trackByKey, useTracks } from '@/features/tracks'
import { useCurrentSession, usePauseSession, useResumeSession } from './api'
import { StateBadge } from './badges'
import { tierText } from './format'
import { useNow } from './tick'
import { formatTimer, phase } from './timer'

/**
 * Compact running-session strip for other pages (Today, Planner): intention, track, time
 * left/elapsed, state, pause/resume and "Open" → /focus. Null when nothing is open, and on
 * /focus itself where the page already shows everything.
 */
export function SessionBanner() {
  const current = useCurrentSession()
  const tracks = useTracks()
  const navigate = useNavigate()
  const location = useLocation()
  const pause = usePauseSession()
  const resume = useResumeSession()
  const session = current.data ?? null
  const now = useNow(session !== null)

  if (!session || location.pathname === '/focus') return null

  const track = trackByKey(tracks.data, session.track_key)
  const paused = session.state === 'paused'
  const overtime = phase(session, now) === 'overtime'
  const busy = pause.isPending || resume.isPending
  const toggle = () => {
    if (busy) return
    if (paused) resume.mutate(session.id)
    else pause.mutate(session.id)
  }

  return (
    <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg border border-border bg-panel px-3 py-2 text-sm">
      <StateBadge state={session.state} />
      <span
        className={`font-mono text-base tabular-nums ${overtime ? 'text-warn' : paused ? 'text-muted' : 'text-fg'}`}
      >
        {formatTimer(session, now)}
      </span>
      <span className={`shrink-0 text-xs font-medium ${tierText(track?.tier)}`}>
        {track?.name ?? session.track_key}
      </span>
      <span
        className="order-last min-w-0 basis-full truncate text-muted sm:order-none sm:basis-0 sm:flex-1"
        title={session.intention}
      >
        {session.intention}
      </span>
      <Button onClick={toggle} disabled={busy} className="py-1">
        {paused ? 'Resume' : 'Pause'}
      </Button>
      <Button variant="primary" onClick={() => navigate('/focus')} hotkey="g f" className="py-1">
        Open
      </Button>
    </div>
  )
}
