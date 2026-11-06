import { rtkApi } from '@/shared/api'
import type { User } from '../model/types'

interface LoginResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: User
}

interface UserCreateBody {
  username: string
  name: string
  password: string
}

interface UserPatchBody {
  username?: string
  name?: string
  password?: string
  is_active?: boolean
  // Explicit `null` clears the chosen color (UI falls back to hash).
  avatar_color?: string | null
}

export const userApi = rtkApi.injectEndpoints({
  endpoints: (b) => ({
    login: b.mutation<LoginResponse, { username: string; password: string }>({
      query: (body) => ({ url: '/auth/login', method: 'POST', body }),
    }),
    logout: b.mutation<{ message: string }, void>({
      query: () => ({ url: '/auth/logout', method: 'POST' }),
    }),
    me: b.query<User, void>({
      query: () => '/auth/me',
      providesTags: [{ type: 'User', id: 'ME' }],
    }),
    listUsers: b.query<User[], void>({
      query: () => '/users',
      providesTags: (res) =>
        res
          ? [
              ...res.map((u) => ({ type: 'User' as const, id: u.id })),
              { type: 'User' as const, id: 'LIST' },
            ]
          : [{ type: 'User' as const, id: 'LIST' }],
    }),
    createUser: b.mutation<User, UserCreateBody>({
      query: (body) => ({ url: '/users', method: 'POST', body }),
      invalidatesTags: [{ type: 'User', id: 'LIST' }],
    }),
    patchUser: b.mutation<User, { id: number; patch: UserPatchBody }>({
      query: ({ id, patch }) => ({ url: `/users/${id}`, method: 'PATCH', body: patch }),
      invalidatesTags: (_r, _e, { id }) => [
        { type: 'User', id },
        { type: 'User', id: 'LIST' },
        { type: 'User', id: 'ME' },
      ],
    }),
    deactivateUser: b.mutation<void, number>({
      query: (id) => ({ url: `/users/${id}`, method: 'DELETE' }),
      invalidatesTags: (_r, _e, id) => [
        { type: 'User', id },
        { type: 'User', id: 'LIST' },
      ],
    }),
  }),
})

export const {
  useLoginMutation,
  useLogoutMutation,
  useMeQuery,
  useLazyMeQuery,
  useListUsersQuery,
  useCreateUserMutation,
  usePatchUserMutation,
  useDeactivateUserMutation,
} = userApi
