import './api/cacheTags'

export type { User } from './model/types'
export {
  authReducer,
  setUser,
  clear,
  passwordChangeRequired,
  sessionExpired,
} from './model/authSlice'
export type { AuthState } from './model/authSlice'
export {
  selectUser,
  selectIsAuthenticated,
  selectIsInitializing,
  selectLogoutReason,
  selectIsLead,
  isLeadUser,
} from './model/selectors'
export { RoleTag } from './ui/RoleTag'
export { buildLoginMessage } from './lib/loginMessage'
// Auth + users endpoints are generated from the OpenAPI schema (D-33). Hook names follow the
// backend handler names; run `npm run codegen` after changing an endpoint.
export {
  useChangePasswordMutation,
  useLoginMutation,
  useLogoutMutation,
  useMeQuery,
  useLazyMeQuery,
  useRefreshMutation,
  useListUsersQuery,
  useLazyListUsersQuery,
  useCreateUserMutation,
  useDeactivateUserMutation,
  useGetUserQuery,
  useLazyGetUserQuery,
  usePatchUserMutation,
  useReactivateUserMutation,
  useResetPasswordMutation,
  useSetUserRoleMutation,
} from '@/shared/api'
export type { LogoutReason } from '@/shared/api'
export type {
  ChangePasswordRequest,
  LoginRequest,
  LoginResponse,
  RoleChangeRequest,
  TemporaryPasswordResponse,
  UserCreateRequest,
  UserPatchRequest,
} from '@/shared/api'
