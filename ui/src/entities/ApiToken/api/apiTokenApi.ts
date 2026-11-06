import { rtkApi } from '@/shared/api'
import type { ApiTokenCreateResponse, ApiTokenListItem } from '../model/types'

export const apiTokenApi = rtkApi.injectEndpoints({
  endpoints: (b) => ({
    listApiTokens: b.query<ApiTokenListItem[], void>({
      query: () => '/auth/api-tokens',
      providesTags: [{ type: 'ApiToken', id: 'LIST' }],
    }),
    issueApiToken: b.mutation<ApiTokenCreateResponse, { name: string }>({
      query: (body) => ({ url: '/auth/api-tokens', method: 'POST', body }),
      invalidatesTags: [{ type: 'ApiToken', id: 'LIST' }],
    }),
    revokeApiToken: b.mutation<void, number>({
      query: (id) => ({ url: `/auth/api-tokens/${id}`, method: 'DELETE' }),
      invalidatesTags: [{ type: 'ApiToken', id: 'LIST' }],
    }),
  }),
})

export const { useListApiTokensQuery, useIssueApiTokenMutation, useRevokeApiTokenMutation } = apiTokenApi
