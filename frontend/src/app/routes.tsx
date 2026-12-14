import { createBrowserRouter, Navigate } from 'react-router-dom'
import { AgentsPage } from '@/features/agents'
import { ApplicationsPage } from '@/features/applications'
import { BraingymPage } from '@/features/braingym'
import { FocusPage } from '@/features/focus'
import { HabitsPage } from '@/features/habits'
import { PlannerPage } from '@/features/planner'
import { PracticePage } from '@/features/practice'
import { ReviewPage } from '@/features/review'
import { SettingsPage } from '@/features/settings'
import { TodayPage } from '@/features/today'
import { TracksPage } from '@/features/tracks'
import { Home } from './Home'
import { Layout } from './Layout'

export const router = createBrowserRouter([
  {
    path: '/',
    element: <Layout />,
    children: [
      { index: true, element: <Home /> },
      { path: 'today', element: <TodayPage /> },
      { path: 'focus', element: <FocusPage /> },
      { path: 'habits', element: <HabitsPage /> },
      { path: 'practice', element: <PracticePage /> },
      { path: 'tracks', element: <TracksPage /> },
      { path: 'planner', element: <PlannerPage /> },
      { path: 'review', element: <ReviewPage /> },
      { path: 'settings', element: <SettingsPage /> },
      { path: 'agents', element: <AgentsPage /> },
      { path: 'applications', element: <ApplicationsPage /> },
      { path: 'braingym', element: <BraingymPage /> },
      // Old address of the profile page (bookmarks, home-screen links).
      { path: 'profile', element: <Navigate to="/" replace /> },
    ],
  },
])
