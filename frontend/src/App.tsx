import { Navigate, createBrowserRouter, RouterProvider, type RouteObject } from 'react-router-dom'

import { RequireAuth } from '@/components/auth/RequireAuth'
import { AppLayout } from '@/components/layout/AppLayout'
import { LoginPage } from '@/pages/LoginPage'
import { MyListsPage } from '@/pages/MyListsPage'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { PlaceholderPage } from '@/pages/PlaceholderPage'
import { SearchPage } from '@/pages/SearchPage'

// Pages inside the app layout (top navigation). Each placeholder is replaced
// by the real page in the issue named on it.
const appPages: RouteObject[] = [
  { index: true, element: <Navigate to="/lists" replace /> },
  { path: 'lists', element: <MyListsPage /> },
  {
    path: 'lists/:listId',
    element: (
      <PlaceholderPage
        title="List"
        description="The list page: tasks, notes, due dates and who can see it."
        issue="#3"
      />
    ),
  },
  {
    path: 'feed',
    element: (
      <PlaceholderPage title="Feed" description="Recently updated lists from the people you follow." issue="#7" />
    ),
  },
  {
    path: 'tasks',
    element: (
      <PlaceholderPage
        title="My tasks"
        description="Your own tasks and group tasks assigned to you, sorted by due date."
        issue="#13"
      />
    ),
  },
  {
    path: 'groups',
    element: (
      <PlaceholderPage
        title="Groups"
        description="Groups you lead or belong to, with their shared lists."
        issue="#12"
      />
    ),
  },
  {
    path: 'game',
    element: (
      <PlaceholderPage
        title="Game"
        description="The daily word game and Sudoku, with your streak and your friends' results."
        issue="#17"
      />
    ),
  },
  {
    path: 'report',
    element: (
      <PlaceholderPage
        title="Monthly report"
        description="Your month in numbers, with an AI summary and tips."
        issue="#22"
      />
    ),
  },
  {
    path: 'profile',
    element: (
      <PlaceholderPage
        title="Profile"
        description="Your bio, social links, followers and your Public lists."
        issue="#6"
      />
    ),
  },
  {
    path: 'settings',
    element: (
      <PlaceholderPage
        title="Settings"
        description="Edit your bio and social links, and choose whether to get emails."
        issue="#6"
      />
    ),
  },
  { path: 'search', element: <SearchPage /> },
  { path: '*', element: <NotFoundPage /> },
]

const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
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
