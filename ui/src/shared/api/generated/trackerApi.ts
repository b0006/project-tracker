import { rtkApi as api } from "../rtkApi";
export const addTagTypes = ["auth", "users"] as const;
const injectedRtkApi = api
  .enhanceEndpoints({
    addTagTypes,
  })
  .injectEndpoints({
    endpoints: (build) => ({
      changePassword: build.mutation<
        ChangePasswordApiResponse,
        ChangePasswordApiArg
      >({
        query: (queryArg) => ({
          url: `/auth/change-password`,
          method: "POST",
          body: queryArg.changePasswordRequest,
        }),
        invalidatesTags: ["auth"],
      }),
      login: build.mutation<LoginApiResponse, LoginApiArg>({
        query: (queryArg) => ({
          url: `/auth/login`,
          method: "POST",
          body: queryArg.loginRequest,
        }),
        invalidatesTags: ["auth"],
      }),
      logout: build.mutation<LogoutApiResponse, LogoutApiArg>({
        query: () => ({ url: `/auth/logout`, method: "POST" }),
        invalidatesTags: ["auth"],
      }),
      me: build.query<MeApiResponse, MeApiArg>({
        query: () => ({ url: `/auth/me` }),
        providesTags: ["auth"],
      }),
      refresh: build.mutation<RefreshApiResponse, RefreshApiArg>({
        query: (queryArg) => ({
          url: `/auth/refresh`,
          method: "POST",
          cookies: {
            skutickr_refresh_token: queryArg.skutickrRefreshToken,
          },
        }),
        invalidatesTags: ["auth"],
      }),
      listUsers: build.query<ListUsersApiResponse, ListUsersApiArg>({
        query: () => ({ url: `/users` }),
        providesTags: ["users"],
      }),
      createUser: build.mutation<CreateUserApiResponse, CreateUserApiArg>({
        query: (queryArg) => ({
          url: `/users`,
          method: "POST",
          body: queryArg.userCreateRequest,
        }),
        invalidatesTags: ["users"],
      }),
      deactivateUser: build.mutation<
        DeactivateUserApiResponse,
        DeactivateUserApiArg
      >({
        query: (queryArg) => ({
          url: `/users/${queryArg.userId}`,
          method: "DELETE",
        }),
        invalidatesTags: ["users"],
      }),
      getUser: build.query<GetUserApiResponse, GetUserApiArg>({
        query: (queryArg) => ({ url: `/users/${queryArg.userId}` }),
        providesTags: ["users"],
      }),
      patchUser: build.mutation<PatchUserApiResponse, PatchUserApiArg>({
        query: (queryArg) => ({
          url: `/users/${queryArg.userId}`,
          method: "PATCH",
          body: queryArg.userPatchRequest,
        }),
        invalidatesTags: ["users"],
      }),
      reactivateUser: build.mutation<
        ReactivateUserApiResponse,
        ReactivateUserApiArg
      >({
        query: (queryArg) => ({
          url: `/users/${queryArg.userId}/reactivate`,
          method: "POST",
        }),
        invalidatesTags: ["users"],
      }),
      resetPassword: build.mutation<
        ResetPasswordApiResponse,
        ResetPasswordApiArg
      >({
        query: (queryArg) => ({
          url: `/users/${queryArg.userId}/reset-password`,
          method: "POST",
        }),
        invalidatesTags: ["users"],
      }),
      setUserRole: build.mutation<SetUserRoleApiResponse, SetUserRoleApiArg>({
        query: (queryArg) => ({
          url: `/users/${queryArg.userId}/role`,
          method: "PATCH",
          body: queryArg.roleChangeRequest,
        }),
        invalidatesTags: ["users"],
      }),
    }),
    overrideExisting: false,
  });
export { injectedRtkApi as trackerApi };
export type ChangePasswordApiResponse =
  /** status 200 Successful Response */ LoginResponse;
export type ChangePasswordApiArg = {
  changePasswordRequest: ChangePasswordRequest;
};
export type LoginApiResponse =
  /** status 200 Successful Response */ LoginResponse;
export type LoginApiArg = {
  loginRequest: LoginRequest;
};
export type LogoutApiResponse = /** status 200 Successful Response */ {
  [key: string]: any;
};
export type LogoutApiArg = void;
export type MeApiResponse = /** status 200 Successful Response */ UserResponse;
export type MeApiArg = void;
export type RefreshApiResponse =
  /** status 200 Successful Response */ RefreshResponse;
export type RefreshApiArg = {
  skutickrRefreshToken?: string | null;
};
export type ListUsersApiResponse =
  /** status 200 Successful Response */ UserResponse[];
export type ListUsersApiArg = void;
export type CreateUserApiResponse =
  /** status 201 Successful Response */ TemporaryPasswordResponse;
export type CreateUserApiArg = {
  userCreateRequest: UserCreateRequest;
};
export type DeactivateUserApiResponse = unknown;
export type DeactivateUserApiArg = {
  userId: number;
};
export type GetUserApiResponse =
  /** status 200 Successful Response */ UserResponse;
export type GetUserApiArg = {
  userId: number;
};
export type PatchUserApiResponse =
  /** status 200 Successful Response */ UserResponse;
export type PatchUserApiArg = {
  userId: number;
  userPatchRequest: UserPatchRequest;
};
export type ReactivateUserApiResponse =
  /** status 200 Successful Response */ UserResponse;
export type ReactivateUserApiArg = {
  userId: number;
};
export type ResetPasswordApiResponse =
  /** status 200 Successful Response */ TemporaryPasswordResponse;
export type ResetPasswordApiArg = {
  userId: number;
};
export type SetUserRoleApiResponse =
  /** status 200 Successful Response */ UserResponse;
export type SetUserRoleApiArg = {
  userId: number;
  roleChangeRequest: RoleChangeRequest;
};
export type UserResponse = {
  avatar_color?: string | null;
  id: number;
  is_active: boolean;
  must_change_password: boolean;
  name: string;
  role: string;
  username: string;
};
export type LoginResponse = {
  access_token: string;
  expires_in: number;
  token_type?: string;
  user: UserResponse;
};
export type ValidationError = {
  ctx?: object;
  input?: any;
  loc: (string | number)[];
  msg: string;
  type: string;
};
export type HttpValidationError = {
  detail?: ValidationError[];
};
export type ChangePasswordRequest = {
  current_password: string;
  new_password: string;
};
export type LoginRequest = {
  password: string;
  username: string;
};
export type RefreshResponse = {
  access_token: string;
  expires_in: number;
  token_type?: string;
};
export type TemporaryPasswordResponse = {
  temporary_password: string;
  user: UserResponse;
};
export type UserCreateRequest = {
  name: string;
  role?: "lead" | "member";
  username: string;
};
export type UserPatchRequest = {
  avatar_color?: string | null;
  name?: string | null;
  username?: string | null;
};
export type RoleChangeRequest = {
  role: "lead" | "member";
};
export const {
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
} = injectedRtkApi;
