import { Navigate, useSearchParams } from 'react-router-dom'
import { ProfilePage } from '@/features/profile'

/**
 * The app opens on the profile (stats first). Today used to live at `/`, so its old day deep link
 * `/?day=YYYY-MM-DD` is forwarded to `/today?day=…`.
 */
export function Home() {
  const [params] = useSearchParams()
  const day = params.get('day')
  if (day) return <Navigate to={`/today?day=${encodeURIComponent(day)}`} replace />
  return <ProfilePage />
}
