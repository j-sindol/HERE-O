import { createBrowserRouter } from 'react-router-dom'
import HomePage from '@/pages/HomePage'
import NotFoundPage from '@/pages/NotFoundPage'
import RescueDashboardPage from '@/pages/RescueDashboardPage'

export const router = createBrowserRouter([
  {
    path: '/',
    element: <RescueDashboardPage />,
  },
  {
    path: '/home',
    element: <HomePage />,
  },
  {
    path: '*',
    element: <NotFoundPage />,
  },
])
