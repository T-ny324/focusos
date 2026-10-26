import { createBrowserRouter } from 'react-router-dom'
import { TodayPage } from '@/features/today/TodayPage'
import { ComingSoon } from './ComingSoon'
import { Layout } from './Layout'
import { NAV } from './nav'

export const router = createBrowserRouter([
  {
    path: '/',
    element: <Layout />,
    children: [
      { index: true, element: <TodayPage /> },
      ...NAV.filter((n) => n.path !== '/').map((n) => ({
        path: n.path.slice(1),
        element: <ComingSoon name={n.label} milestone={n.milestone} />,
      })),
    ],
  },
])
