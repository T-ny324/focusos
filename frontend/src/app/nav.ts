/** Page registry: route path, label, module (for the implemented badge) and the `g <key>` shortcut. */
export interface NavItem {
  path: string
  label: string
  module: string
  key: string
  milestone: string
}

export const NAV: NavItem[] = [
  { path: '/', label: 'Today', module: 'planner', key: 't', milestone: 'M0' },
  { path: '/focus', label: 'Focus', module: 'sessions', key: 'f', milestone: 'M1' },
  { path: '/habits', label: 'Habits', module: 'habits', key: 'h', milestone: 'M1' },
  { path: '/practice', label: 'Practice', module: 'practice', key: 'q', milestone: 'M1' },
  { path: '/tracks', label: 'Tracks', module: 'tracks', key: 'k', milestone: 'M1' },
  { path: '/planner', label: 'Planner', module: 'planner', key: 'p', milestone: 'M1' },
  { path: '/review', label: 'Review', module: 'review', key: 'r', milestone: 'M1' },
  {
    path: '/applications',
    label: 'Applications',
    module: 'applications',
    key: 'a',
    milestone: 'M2',
  },
  { path: '/braingym', label: 'Brain gym', module: 'braingym', key: 'b', milestone: 'M2' },
  { path: '/profile', label: 'Profile', module: 'profile', key: 'm', milestone: 'M3' },
  { path: '/agents', label: 'Agents', module: 'agents', key: 'g', milestone: 'M1' },
  { path: '/settings', label: 'Settings', module: 'prefs', key: ',', milestone: 'M1' },
]
