import { rtkApi as api } from "../rtkApi";
export const addTagTypes = ["auth"] as const;
const injectedRtkApi = api
  .enhanceEndpoints({
    addTagTypes,
  })
  .injectEndpoints({
    endpoints: (build) => ({
      me: build.query<MeApiResponse, MeApiArg>({
        query: () => ({ url: `/auth/me` }),
        providesTags: ["auth"],
      }),
    }),
    overrideExisting: false,
  });
export { injectedRtkApi as trackerApi };
export type MeApiResponse = /** status 200 Successful Response */ UserResponse;
export type MeApiArg = void;
export type UserResponse = {
  avatar_color?: string | null;
  id: number;
  is_active: boolean;
  must_change_password: boolean;
  name: string;
  role: string;
  username: string;
};
export const { useMeQuery, useLazyMeQuery } = injectedRtkApi;
