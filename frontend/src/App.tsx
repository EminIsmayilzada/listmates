import { Navigate, createBrowserRouter, RouterProvider, type RouteObject } from 'react-router-dom'

import { RequireAuth } from '@/components/auth/RequireAuth'
import { AppLayout } from '@/components/layout/AppLayout'
import { FeedPage } from '@/pages/FeedPage'
import { FollowRequestsPage } from '@/pages/FollowRequestsPage'
import { GroupPage } from '@/pages/GroupPage'
import { GroupsPage } from '@/pages/GroupsPage'
import { LoginPage } from '@/pages/LoginPage'
import { MyListsPage } from '@/pages/MyListsPage'
import { MyTasksPage } from '@/pages/MyTasksPage'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { PrivacyPage } from '@/pages/PrivacyPage'
import { OwnProfileRedirect, ProfilePage } from '@/pages/ProfilePage'
import { SearchPage } from '@/pages/SearchPage'
import { SettingsPage } from '@/pages/SettingsPage'
import { TermsPage } from '@/pages/TermsPage'

// Pages inside the app layout (top navigation).
const appPages: RouteObject[] = [
  { index: true, element: <Navigate to="/lists" replace /> },
  { path: 'lists', element: <MyListsPage /> },
  {
    // Loaded only when a list is opened: the notes editor (BlockNote) is large.
    path: 'lists/:listId',
    lazy: async () => ({ Component: (await import('@/pages/ListPage')).ListPage }),
  },
  { path: 'feed', element: <FeedPage /> },
  { path: 'follow-requests', element: <FollowRequestsPage /> },
  { path: 'tasks', element: <MyTasksPage /> },
  { path: 'groups', element: <GroupsPage /> },
  { path: 'groups/:groupId', element: <GroupPage /> },
  {
    path: 'game',
    lazy: async () => ({ Component: (await import('@/pages/GamePage')).GamePage }),
  },
  {
    // Loaded only when opened: the chart library (Recharts) is large.
    path: 'report',
    lazy: async () => ({ Component: (await import('@/pages/ReportPage')).ReportPage }),
  },
  { path: 'profile', element: <OwnProfileRedirect /> },
  { path: 'u/:userId', element: <ProfilePage /> },
  { path: 'settings', element: <SettingsPage /> },
  { path: 'search', element: <SearchPage /> },
  { path: '*', element: <NotFoundPage /> },
]

const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
  // Public, without signing in: Google's app verification needs them, and so do visitors.
  { path: '/privacy', element: <PrivacyPage /> },
  { path: '/terms', element: <TermsPage /> },
  {
    // Everything else needs a signed-in user; RequireAuth sends others to /login.
    element: <RequireAuth />,
    children: [{ element: <AppLayout />, children: appPages }],
  },
])

function App() {
  return <RouterProvider router={router} />
}

export default App
