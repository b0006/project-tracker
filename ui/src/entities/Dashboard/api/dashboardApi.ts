import { rtkApi } from '@/shared/api'
import type { Dashboard } from '../model/types'

export const dashboardApi = rtkApi.injectEndpoints({
  endpoints: (b) => ({
    getDashboard: b.query<Dashboard, void>({
      query: () => '/dashboard',
      providesTags: [{ type: 'Dashboard', id: 'ME' }],
    }),
  }),
})

export const { useGetDashboardQuery } = dashboardApi
