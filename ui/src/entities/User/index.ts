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
  selectCanAssignOthers,
  canAssignOthers,
  isSubLead,
} from './model/selectors'
export { RoleTag } from './ui/RoleTag'
export { buildLoginMessage } from './lib/loginMessage'
export { startSession } from './lib/startSession'
export {
  EMAIL_MAX,
  EMAIL_INVALID,
  TELEGRAM_RE,
  TELEGRAM_INVALID,
  LINK_SESSION_ENDED,
  normalizeEmail,
  normalizeTelegram,
  isValidTelegram,
  emailDiffers,
  contactPatch,
  CONTACT_FIELD_OF_CODE,
} from './lib/contactRules'
export type { ContactValues } from './lib/contactRules'
export { profileZoneOf } from './lib/profileZone'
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
  // The lead's one-time sign-in link for a teammate (05.1-11). The URL is shown once.
  useCreateLoginLinkMutation,
  // Sign-in options and the email-link sign-in (05.1-05). Public routes: no session needed.
  useGetAuthOptionsQuery,
  useRequestEmailLinkMutation,
  useSignInWithCodeMutation,
  useConsumeEmailLinkMutation,
  // Email confirmation (05.1-08). verify-email is public; the resend needs a session.
  useVerifyEmailMutation,
  useResendVerificationMutation,
  // Self-registration at /group12 (05.1-16). Public: no session needed.
  useRegisterMutation,
} from '@/shared/api'
export type { LogoutReason } from '@/shared/api'
export type {
  AuthOptionsResponse,
  EmailLinkAccepted,
  EmailLinkCodeRequest,
  EmailLinkConsumeRequest,
  EmailLinkRequest,
  ChangePasswordRequest,
  LoginRequest,
  LoginLinkResponse,
  LoginResponse,
  RegisterRequest,
  RoleChangeRequest,
  TemporaryPasswordResponse,
  UserCreateRequest,
  UserPatchRequest,
  VerifyEmailRequest,
  VerifyEmailResponse,
  VerifyResendAccepted,
} from '@/shared/api'
