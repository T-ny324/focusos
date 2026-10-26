import { createBrowserRouter } from 'react-router-dom'
import { AgentsPage } from '@/features/agents'
import { FocusPage } from '@/features/focus'
import { HabitsPage } from '@/features/habits'
import { PlannerPage } from '@/features/planner'
import { PracticePage } from '@/features/practice'
import { ReviewPage } from '@/features/review'
import { SettingsPage } from '@/features/settings'
import { TodayPage } from '@/features/today'
import { TracksPage } from '@/features/tracks'
import { ComingSoon } from './ComingSoon'
import { Layout } from './Layout'

export const router = createBrowserRouter([
  {
    path: '/',
    element: <Layout />,
    children: [
      { index: true, element: <TodayPage /> },
      { path: 'focus', element: <FocusPage /> },
      { path: 'habits', element: <HabitsPage /> },
      { path: 'practice', element: <PracticePage /> },
      { path: 'tracks', element: <TracksPage /> },
      { path: 'planner', element: <PlannerPage /> },
      { path: 'review', element: <ReviewPage /> },
      { path: 'settings', element: <SettingsPage /> },
      { path: 'agents', element: <AgentsPage /> },
      { path: 'applications', element: <ComingSoon name="Applications" milestone="M2" /> },
      { path: 'braingym', element: <ComingSoon name="Brain gym" milestone="M2" /> },
      { path: 'profile', element: <ComingSoon name="Profile" milestone="M3" /> },
    ],
  },
])
