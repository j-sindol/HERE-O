import { createBrowserRouter } from 'react-router-dom'
import { Layout } from '@/components/Layout'
import AdminMainPage from '@/pages/AdminMainPage'
import BuildingDetailPage from '@/pages/BuildingDetailPage'
import BuildingsListPage from '@/pages/BuildingsListPage'
import BuildingCreatePage from '@/pages/BuildingCreatePage'
import RescueDashboardPage from '@/pages/RescueDashboardPage'
import NotFoundPage from '@/pages/NotFoundPage'

export const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      {
        path: '/',
        element: <AdminMainPage />,
      },
      {
        path: '/buildings',
        element: <BuildingsListPage />,
      },
      {
        path: '/buildings/new',
        element: <BuildingCreatePage />,
      },
      {
        path: '/buildings/:buildingId',
        element: <BuildingDetailPage />,
      },
    ],
  },
  {
    path: '/demo',
    element: <RescueDashboardPage />,
  },
  {
    path: '*',
    element: <NotFoundPage />,
  },
])
