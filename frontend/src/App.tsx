import { Navigate, createBrowserRouter, RouterProvider } from 'react-router-dom'

import { AppLayout } from '@/components/layout/AppLayout'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { PlaceholderPage } from '@/pages/PlaceholderPage'
import { SearchPage } from '@/pages/SearchPage'

// Each placeholder is replaced by the real page in the issue named on it.
const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      { index: true, element: <Navigate to="/lists" replace /> },
      {
        path: 'lists',
        element: (
          <PlaceholderPage
            title="My lists"
            description="All your lists: open one, drag to reorder, or make a new one."
            issue="#2"
          />
        ),
      },
      {
        path: 'feed',
        element: (
          <PlaceholderPage
            title="Feed"
            description="Recently updated lists from the people you follow."
            issue="#7"
          />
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
    ],
  },
])

function App() {
  return <RouterProvider router={router} />
}

export default App
