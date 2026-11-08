# Frontend pattern library

Team conventions for React + TypeScript + Feature-Sliced Design, taken from Andrii's own production projects.
Audience: a team of about 6 frontend devs (Junior to Middle+) from the Ulbi TV community.
Source survey: `../research_notes/frontend_stack_inventory.md`. All file paths below are relative to `~/Library/Mobile Documents/com~apple~CloudDocs/Developer/`.

How to read this document:
- **Rule** = mandatory and enforced by lint or CI.
- **Default** = what we do unless the PR says why not.
- Code excerpts are real code from the projects. Comments were trimmed and `…` marks elided lines.

---

## 0. TL;DR

| Concern | Decision |
|---|---|
| Framework | React 19.2 SPA on Vite 8. Use Next.js or Astro only for marketing sites |
| Language | TypeScript 6.0, `strict` + `verbatimModuleSyntax` + `erasableSyntaxOnly` + `noUnusedLocals` (+ `noUncheckedIndexedAccess`, new) |
| UI kit | Ant Design 6 (≥ 6.5), themed through `ConfigProvider` tokens with `cssVar` |
| Server state | RTK Query: one `rtkApi`, endpoints injected per entity |
| Client state | Redux Toolkit slices, only for real client state (auth session, UI prefs) |
| Routing | `react-router` 8, a `routeConfig` map, lazy pages |
| Forms | AntD `Form` + `Form.useForm<T>()` |
| i18n | i18next + react-i18next + http-backend + language detector, namespaced JSON in `public/locales` |
| Styling | AntD tokens first, then CSS Modules for custom layout. No raw hex outside the theme. No large inline `style={{}}` |
| Architecture | FSD: `app / pages / widgets / features / entities / shared`, PascalCase slices, `index.ts` public API |
| Tests | Vitest 4 + Testing Library + MSW 2 (unit/integration), Playwright (e2e), Storybook 10 (`shared/ui`) |
| Lint / format | ESLint 10 flat + typescript-eslint + react-hooks + **eslint-plugin-boundaries** (FSD) + steiger (advisory). Prettier with a committed config. knip |
| Git | Branch → PR → squash merge. Conventional Commits enforced with commitlint. husky + lint-staged |
| CI | typecheck → lint → lint:fsd → test → build on every PR |

---

## 1. Recommended stack and why

Use the newest versions that already run in production in Andrii's projects (royalCRM, apple-tree, teensformigrants). Do not use the bleeding edge.

| Package | Version | Why / where it is proven |
|---|---|---|
| `react`, `react-dom` | `^19.2.8` | All SPAs are on 19.2.x (`royalCRM/ui`, `apple-tree/ui`). teensformigrants runs 19.3.1. Move up once the team template is stable |
| `vite` + `@vitejs/plugin-react` | `^8.2` | Vite 8 runs in Affini, apple-tree, royalCRM and teens. Six older projects are still on 7.x |
| `typescript` | `~6.0.3` | royalCRM and apple-tree use it. TS 7.0.2 (teens) works, but it is the newest and lint tooling may lag. Juniors should not have to debug a compiler |
| `antd`, `@ant-design/icons` | `^6.5`, `^6.3` | Every SPA uses AntD 6. Fast CRUD/admin delivery, built-in a11y, built-in locale packs |
| `@reduxjs/toolkit`, `react-redux` | `^2.12`, `^9.3` | Every project uses it. RTK Query covers caching, invalidation and loading states. Ulbi students already know Redux |
| `react-router` | `^8.3` | royalCRM, apple-tree and teens use it. Import from `react-router`, **not** `react-router-dom` |
| `i18next`, `react-i18next`, `i18next-http-backend`, `i18next-browser-languagedetector` | `^26`, `^17` | royalCRM. Affini/artancrm/kopkocrm are on 25/16 |
| `dayjs` | `^1.11` | Matches AntD DatePicker. Wrap it in `shared/lib/datetime` (see apple-tree's ban) |
| `vitest`, `@testing-library/react`, `@testing-library/user-event`, `jsdom`, `msw` | `^4.1`, `^16.3`, `^14`, latest, `^2.6` | Affini/ui has the most mature setup (580 tests, MSW handlers) |
| `@playwright/test` | `^1.64` | apple-tree (41 specs), teens, Affini/e2e |
| `storybook`, `@storybook/react-vite` | `^10.4` | Affini/ui, for `shared/ui` only |
| `eslint`, `typescript-eslint`, `eslint-plugin-react-hooks`, `eslint-plugin-boundaries`, `eslint-import-resolver-typescript` | `^10.8`, `^8.6` | apple-tree/royalCRM config |
| `steiger` + `@feature-sliced/steiger-plugin` | `^0.5.13` / `^0.6` | Official FSD linter, which the Ulbi community knows. Affini runs it in advisory mode |
| `prettier`, `knip`, `husky`, `lint-staged`, `@commitlint/cli` | `^3.9`, `^5.85`, `^9`, `^16`, latest | Affini/artancrm/kopkocrm. commitlint is new: no project has it yet |

**Not in the stack:** Zustand, TanStack Query, axios, react-hook-form, MUI, Tailwind (in SPAs) and styled-components. None of Andrii's projects use them. Adding a second way to do the same thing hurts a mixed-seniority team. If someone wants one of them, they bring an ADR.

**Ulbi TV delta:** the course uses Webpack, Jest, Loki and a custom `eslint-plugin-fsd-paths`. We use Vite, Vitest, Playwright/Storybook, and eslint-plugin-boundaries + steiger. The folder conventions (PascalCase slices, `model/{types,slice,selectors,services}`, `StoreProvider`, `routeConfig`, `getRouteX()`, `.async.tsx` pages) stay the same. `kopkocrm/ui` already looks like the Ulbi project, so it is the easiest onboarding reference.

Versions: before bootstrapping, check current releases and migration notes through Context7. Do not trust memory.

---

## 2. FSD structure

### 2.1 Reference tree

This is a merge of `kopko_polishing/kopkocrm/ui/src` (conventions) and `apple-tree/ui/src` (page groups, `shared/ui` kit).

```
src/
├── app/                               # init only, no business logic
│   ├── App.tsx                        # provider composition
│   ├── providers/
│   │   ├── ErrorBoundary/{ui,index.ts}
│   │   ├── StoreProvider/
│   │   │   ├── config/{store.ts,StateSchema.ts}
│   │   │   ├── ui/StoreProvider.tsx
│   │   │   └── index.ts
│   │   ├── ThemeProvider/{config,lib,ui,index.ts}
│   │   ├── AuthProvider/{lib,ui,index.ts}     # boot probe: refresh → /me
│   │   └── router/
│   │       ├── config/routeConfig.tsx
│   │       ├── types/AppRoutesProps.ts
│   │       ├── ui/{AppRouter.tsx,RequireAuth.tsx,RouteTitle.tsx}
│   │       └── index.ts
│   ├── layouts/MainLayout/
│   └── styles/index.css
├── pages/                             # one slice per route; may group: pages/admin/*, pages/public/*
│   └── CustomerListPage/
│       ├── ui/{CustomerListPage.tsx,CustomerListPage.async.tsx}
│       └── index.ts
├── widgets/                           # composed blocks: Header, Sidebar, DataTable, ListPageLayout
├── features/                          # one user action each: AuthByCredentials, LangSwitcher, SendMessage
│   └── AuthByCredentials/
│       ├── model/types/loginForm.ts
│       ├── ui/LoginForm/{LoginForm.tsx,index.ts}
│       └── index.ts
├── entities/                          # business nouns: User, Customer, Job, Invoice
│   └── User/
│       ├── api/{userAdminApi.ts,passwordApi.ts}      # rtkApi.injectEndpoints
│       ├── model/
│       │   ├── types/user.ts
│       │   └── slice/{authSlice.ts,selectors.ts,types.ts,index.ts}
│       ├── lib/access/{useAccess.ts,Can.tsx}
│       ├── ui/                                       # UserAvatar, UserRoleTag
│       └── index.ts
└── shared/                            # no business knowledge
    ├── api/{rtkApi.ts,baseQuery.ts,tokenManager.ts,apiConfig.ts,errorDetail.ts,index.ts}
    ├── config/{i18n/,theme/,routes.ts,rbacMatrix.generated.ts}
    ├── const/{router.ts,languages.ts,storageKeys.ts}
    ├── lib/{hooks/,datetime/,format/,…}
    ├── ui/{Button,Card,PageHeader,…}/  # each with index.ts (+ .stories.tsx)
    └── types/
```

Real counts, for scale: kopkocrm has 22 entities, 17 features, 10 widgets and 23 pages. Affini has 51 entities, 72 features, 12 widgets and 13 pages. **If features outnumber entities 3:1 and widgets stay rare (Affini), composition is landing in features that should be widgets or pages.**

### 2.2 Layers: what goes where

| Layer | Holds | Decision test |
|---|---|---|
| `app` | providers, router, store setup, global styles, layouts | "Would a second app built from the same slices need this exact wiring?" |
| `pages` | route component: composes widgets/features, reads params, sets the title | One per route. Thin |
| `widgets` | a self-sufficient UI block made of several features/entities (Header, DataTable with filters) | Reused on 2+ pages, or too big for a page |
| `features` | **one user action** with business value: `SendMessage`, `ScheduleVisit`, `LangSwitcher` | Name it with a verb or a "do-X" noun |
| `entities` | business noun: types, RTKQ endpoints, selectors, small presentational UI (`EventStatusTag`) | No user scenario logic |
| `shared` | infra and UI kit with zero domain knowledge | "Could this be an npm package?" |

### 2.3 Segments (rule)

| Segment | Content |
|---|---|
| `ui/` | React components (+ co-located `*.test.tsx`, `*.stories.tsx`, `*.module.css`) |
| `model/` | `types/`, `slice/` (createSlice), `selectors/`, `services/` (thunks), `consts/` |
| `api/` | `<name>Api.ts` = `rtkApi.injectEndpoints(...)` |
| `lib/` | slice-private helpers and hooks |
| `config/` | slice-private constants and config |

Do not create `components/`, `hooks/`, `utils/` or `helpers/` folders. steiger's `fsd/segments-by-purpose` and `fsd/no-reserved-folder-names` catch them.

### 2.4 Naming (rule)

- Slices are **PascalCase**: `entities/User`, `features/AuthByCredentials`. This is the majority convention across Andrii's projects and the Ulbi convention. teensformigrants (`entities/news`) and food4sure (`food-ask`) are the outliers. Do not copy them.
- Components are `PascalCase.tsx`. Hooks are `useX.ts`. Selectors are `getX`. Route helpers are `getRouteX()`.
- Feature names start with a verb or describe an action: `CreateEvent`, `ExcludeMember`, `EditNotificationPreferences` (Affini).

### 2.5 Public API: `index.ts` (rule)

Every slice in `entities`, `features`, `widgets` and `pages` has an `index.ts`. Outside the slice you import **only** from it.

```ts
// kopko_polishing/kopkocrm/ui/src/entities/User/index.ts (excerpt)
export type { User, CrmRoleCode, Staff, StaffUpdate } from "./model";
export { hasAnyPermission, hasAllPermissions } from "./model";
export {
  authReducer, postLogin, loggedIn, logout, initAuth,
  getAuthUser, getIsAuthenticated, getAuthIsInitialized,
} from "./model";
export type { AuthSchema, LoginError } from "./model";
export { useAccess } from "./lib/access";
export {
  useGetCurrentProfileQuery,
  useUpdateCurrentProfileMutation,
} from "./api/userAdminApi";
```

- Export hooks and types explicitly. **No `export *`**: it hides what is public and breaks tree-shaking hints.
- `shared` has no slices, so import from segment barrels: `@/shared/api`, `@/shared/lib/hooks`, `@/shared/ui/PageHeader`.
- Pages are barrelled too. Affini deliberately left pages unbarrelled and then had to switch steiger's `fsd/public-api` rule off. Do not repeat that.
- Inside a slice, use relative imports (`../model/types`). Across slices, use `@/layer/Slice`.

Current state: artancrm and kopkocrm have 0–1 deep imports. teensformigrants has about 106 (`@/entities/news/api`), and that is what we are avoiding.

### 2.6 Import direction (rule)

```
app → pages → widgets → features → entities → shared
```

- A layer imports only from layers **below** it.
- **No imports between slices on the same layer.** A feature never imports another feature. If two features need the same piece, move it down (entity or shared) or compose them one layer up (widget or page).
  - The one recorded exception in this tracker: any feature may import `features/MarkdownEditor` (ADR 0020, `docs/adr/0020-features-may-import-markdown-editor.md`).
- `shared` may import **types only** from `app`, for the typed Redux hooks (`RootState`, `AppDispatch`).

### 2.7 Cross-entity references: `@x` (rule)

None of Andrii's projects use `@x` yet. apple-tree solves this by allowing entity→entity **type-only** imports. Team rule:

1. **Type-only** references between entities are allowed (`import type { Trip } from '@/entities/Trip'`), as in the apple-tree lint config below.
2. If an entity needs **runtime** code from a sibling, use the official FSD `@x` notation. Export it from a dedicated cross-import file so the coupling is visible and greppable:

```ts
// entities/Trip/@x/Booking.ts — "what Trip exposes to Booking"
export type { Trip } from '../model/types';
export { formatTripLabel } from '../lib/formatTripLabel';

// entities/Booking/model/types.ts
import type { Trip } from '@/entities/Trip/@x/Booking';
```

3. More than two `@x` files on one entity is a design smell. Discuss merging the entities or moving the logic to a feature.
4. **Never** for features or widgets. There you compose upward instead.

### 2.8 Enforcement

Copy `apple-tree/ui/eslint.config.js`. It is the only config in the projects where **slice isolation** fails lint. royalCRM's version enforces layer direction only, because its element patterns (`src/features/**`) treat a whole layer as one element.

```js
// apple-tree/ui/eslint.config.js (excerpt, lines ~395-560)
'boundaries/elements': [
  { type: 'app', pattern: 'src/app/**' },
  { type: 'pages', pattern: 'src/pages/*', capture: ['elementName'] },
  { type: 'widgets', pattern: 'src/widgets/*', capture: ['elementName'] },
  { type: 'features', pattern: 'src/features/*', capture: ['elementName'] },
  { type: 'entities', pattern: 'src/entities/*', capture: ['elementName'] },
  { type: 'shared', pattern: 'src/shared/**' },
],
…
{ from: { element: { type: 'features' } },
  allow: { to: { element: { type: ['entities', 'shared'] } } } },
{ from: { element: { type: 'shared' } },
  allow: { to: { element: { type: 'app' } }, dependency: { kind: 'type' } } },
{ from: { element: { type: 'features', captured: { elementName: '*' } } },
  disallow: { to: { element: { type: 'features',
    captured: { elementName: '!{{from.elementName}}' } } } },
  message: SAME_LAYER_MESSAGE },
{ from: { element: { type: 'entities', captured: { elementName: '*' } } },
  allow: { to: { element: { type: 'entities', captured: { elementName: '*' } } },
           dependency: { kind: 'type' } } },
```

Required companion: `settings['import/resolver'] = { typescript: { project: './tsconfig.json' } }`. Without it, boundaries cannot resolve `@/…` and **silently skips** those imports (noted in `royalCRM/ui/eslint.config.js`).

Run **steiger** next to it (`npx steiger src`) with the recommended config. Do not switch rules off wholesale the way `Affini/ui/steiger.config.js` does (7 rules off).

**Do not keep the repo in iCloud Drive.** steiger's chokidar scanner sees 0 files there and reports "No problems found!" (documented in `Affini/ui/steiger.config.js` and `scripts/fsd-boundaries.mjs`). iCloud also creates duplicates like `package 2.json`, `vitest.config 2.ts` and `website 2.json`. Clone into `~/code`.

---

## 3. API layer (RTK Query)

### 3.1 Shape

```
shared/api/
├── apiConfig.ts      # getEndpoint('/x') → `${VITE_API_BASE}/api/v1/x`
├── tokenManager.ts   # access token in memory
├── baseQuery.ts      # fetchBaseQuery + reauth (single-flight refresh)
├── rtkApi.ts         # createApi, tagTypes, endpoints: () => ({})
├── errorDetail.ts    # getErrorDetail / getErrorCode
└── index.ts
entities/<X>/api/<x>Api.ts   # rtkApi.injectEndpoints({...})
```

### 3.2 Base URL helper

```ts
// kopko_polishing/kopkocrm/ui/src/shared/api/apiConfig.ts
const API_BASE: string = import.meta.env.VITE_API_BASE ?? "";

export function getEndpoint(endpoint: string, version = "v1"): string {
  return `${API_BASE}/api/${version}${endpoint}`;
}
export function getPublicEndpoint(path: string): string {
  return `${API_BASE}/api/public${path}`;
}
```

In dev, Vite proxies `/api` to the backend (`kopkocrm/ui/vite.config.ts`, `server.proxy['/api']`). That keeps `VITE_API_BASE` empty and avoids CORS.

### 3.3 Root API

```ts
// royalCRM/ui/src/shared/api/rtkApi.ts (trimmed)
import { createApi } from '@reduxjs/toolkit/query/react';
import { baseQueryWithReauth } from '@/shared/api/baseQuery';

export const rtkApi = createApi({
  reducerPath: 'api',
  baseQuery: baseQueryWithReauth,
  endpoints: () => ({}),
  tagTypes: ['User', 'Course', 'Topic', 'Lesson', 'Quiz', /* … */],
});
```

Rule: `tagTypes` is a plain list. Put the "why this tag exists" history in the endpoint file or the PR, not as a 10-line comment per tag (royalCRM's list is 100 lines for 30 tags).

### 3.4 Entity endpoints with tag invalidation

```ts
// Affini/ui/src/entities/Event/api/eventApi.ts (excerpt)
export const eventApi = rtkApi.injectEndpoints({
  endpoints: (b) => ({
    getEvents: b.query<EventRow[], void>({
      query: () => ({ url: getEndpoint("/events") }),
      providesTags: (res) =>
        res
          ? [...res.map((e) => ({ type: "Event" as const, id: e.id })),
             { type: "Event" as const, id: "LIST" }]
          : [{ type: "Event" as const, id: "LIST" }],
    }),
    createEvent: b.mutation<EventRow, EventCreate>({
      query: (body) => ({ url: getEndpoint("/events"), method: "POST", body }),
      invalidatesTags: [{ type: "Event", id: "LIST" }],
    }),
    patchEvent: b.mutation<EventRow, { id: number; patch: EventPatch }>({
      query: ({ id, patch }) => ({
        url: getEndpoint(`/events/${id}`), method: "PATCH", body: patch }),
      invalidatesTags: (_res, _err, { id }) => [
        { type: "Event", id }, { type: "Event", id: "LIST" }],
    }),
  }),
});
export const { useGetEventsQuery, useCreateEventMutation, usePatchEventMutation } = eventApi;
```

Conventions:
- A list query provides `{type, id}` for each row plus `{type, id: 'LIST'}`.
- Create invalidates `LIST`. Update and delete invalidate the row id and `LIST`.
- Request and response types live in `model/types.ts` and mirror the backend schema.
- URL path params pass through `pathSegment()` (`Affini/ui/src/shared/api/pathSegment.ts`, `apple-tree/ui/src/shared/api/pathSegment.ts`), which encodes and rejects `/` and `..`.

### 3.5 Token storage

**Default: access token in memory, refresh token in an httpOnly cookie** (kopkocrm, artancrm, Affini). royalCRM and apple-tree keep both tokens in `localStorage` through `tokenStorage`. That is easier but readable by XSS, so do not use it for new projects.

```ts
// kopko_polishing/kopkocrm/ui/src/shared/api/tokenManager.ts (excerpt)
// SECURITY: Access token is stored ONLY in memory, never localStorage/sessionStorage.
// The refresh token is stored in an HTTP-only cookie by the server.
let accessToken: string | null = null;
let tokenExpiresAt: number | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
  if (token) {
    try { tokenExpiresAt = decodeJwtPayload(token).exp * 1000; }
    catch { tokenExpiresAt = null; }
  } else {
    tokenExpiresAt = null;
  }
}
export function getAccessToken(): string | null { return accessToken; }
export function isTokenExpiringSoon(bufferMs = 60000): boolean {
  if (!tokenExpiresAt) return true;
  return Date.now() + bufferMs >= tokenExpiresAt;
}
```

The base query needs `credentials: 'include'` so the refresh cookie is sent (`kopkocrm/ui/src/shared/api/rtkApi.ts`).

### 3.6 Refresh: single flight with three outcomes

This is the best pattern in the projects. Concurrent 401s share **one** refresh. A network failure (`unreachable`) does **not** log the user out.

```ts
// royalCRM/ui/src/shared/api/baseQuery.ts (lines 59-104, comments trimmed)
export type RefreshOutcome = 'ok' | 'rejected' | 'unreachable';
let refreshing: Promise<RefreshOutcome> | null = null;
let refreshInFlight = false;

export const tryRefresh = async (): Promise<RefreshOutcome> => {
  if (refreshing) return refreshing;
  if (refreshInFlight) return 'unreachable';
  refreshInFlight = true;
  refreshing = (async (): Promise<RefreshOutcome> => {
    try {
      const res = await fetch(`${import.meta.env.VITE_API_URL || ''}/api/v1/auth/refresh`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, /* … */ });
      if (!res.ok) {
        if (res.status === 401 || res.status === 403) { tokenStorage.clear(); return 'rejected'; }
        return 'unreachable';                     // 5xx: server unwell, session may be fine
      }
      tokenStorage.set(/* new tokens */);
      return 'ok';
    } catch { return 'unreachable'; }              // network/DNS/CORS: no verdict
  })();
  const ok = await refreshing;
  queueMicrotask(() => { refreshing = null; refreshInFlight = false; });
  return ok;
};
```

```ts
// royalCRM/ui/src/shared/api/baseQuery.ts (lines 135-161, comments trimmed)
export const baseQueryWithReauth: BaseQueryFn<
  string | FetchArgs, unknown, FetchBaseQueryError, { skipReauth?: boolean }
> = async (args, api, extraOptions) => {
  let result = await rawBaseQuery(args, api, extraOptions);
  if (result.error && result.error.status === 401 && !extraOptions?.skipReauth) {
    const outcome = await tryRefresh();
    if (outcome === 'ok') {
      result = await rawBaseQuery(args, api, extraOptions);
    } else if (outcome === 'rejected') {
      redirectToLogin();                // window.location.replace(`/login?from=…`)
    }
    // 'unreachable' → return the original 401; the next request retries
  }
  return result;
};
```

Extras worth adopting:
- **`skipReauth` / `anonymous` in `extraOptions`** for public endpoints whose 401 is a business answer (magic link, public forms). See `apple-tree/ui/src/shared/api/baseQuery.ts` (`BaseQueryExtraOptions`).
- **Proactive refresh** when the token expires within 60 s (`kopkocrm/ui/src/shared/api/rtkApi.ts`: `isTokenExpiringSoon()` → `refreshSession()`).
- **Reset the cache on logout:** `api.dispatch(rtkApi.util.resetApiState())` (kopkocrm), so user A's data never shows for user B.
- **Send `Accept-Language`** from `i18n.language` in `prepareHeaders` (royalCRM).

### 3.7 Error handling

```ts
// kopko_polishing/kopkocrm/ui/src/shared/api/errorDetail.ts
export function getErrorDetail(err: unknown): string | null {
  const data = (err as { data?: { detail?: unknown } } | undefined)?.data;
  return typeof data?.detail === "string" ? data.detail : null;
}
export function getErrorCode(err: unknown): string | null {
  const plain = getErrorDetail(err);
  if (plain !== null) return plain;
  const detail = (err as { data?: { detail?: unknown } } | undefined)?.data?.detail;
  if (detail && typeof detail === "object" && !Array.isArray(detail)) {
    const code = (detail as { code?: unknown }).code;
    return typeof code === "string" ? code : null;
  }
  return null;
}
```

Rules:
- The backend returns machine **codes**. The UI maps each code to an i18n key and never shows raw server text (`loginErrorKey()` in `kopkocrm/ui/src/features/AuthByCredentials/ui/LoginForm/LoginForm.tsx`).
- Show toasts through `App.useApp()` (`message`, `notification`, `modal`), not static `message.error()`, so they pick up the theme.
- Structured 403s (forbidden resource, terms required) are handled in the base query **before** the 401 → refresh branch. Otherwise the client loops (`Affini/ui/src/shared/api/baseQueryWithReauth.ts` header).
- Field-level validation errors are mapped onto AntD `form.setFields([...])` (`teensformigrants/ui/src/shared/api/fieldErrors.ts`).

---

## 4. State management

### 4.1 Store

```ts
// kopko_polishing/kopkocrm/ui/src/app/providers/StoreProvider/config/store.ts (trimmed)
export function createReduxStore(initialState?: Partial<StateSchema>) {
  const store = configureStore({
    reducer: {
      ui: uiReducer,
      auth: authReducer,
      [rtkApi.reducerPath]: rtkApi.reducer,
    },
    devTools: import.meta.env.DEV
      ? { actionSanitizer: sanitizeAction, stateSanitizer: sanitizeState }
      : false,
    preloadedState: initialState as Parameters<typeof configureStore>[0]["preloadedState"],
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  });
  setupListeners(store.dispatch);
  return store;
}
export type AppStore = ReturnType<typeof createReduxStore>;
export type AppDispatch = AppStore["dispatch"];
export type RootState = ReturnType<AppStore["getState"]>;
```

- Use a factory (`createReduxStore`), not a module singleton, so tests get a fresh store. Affini exports a singleton and then rebuilds the reducer map by hand in `src/test/renderWithProviders.tsx`.
- DevTools are off in prod and **sanitized** in dev (tokens, PII).

### 4.2 Typed hooks

```ts
// royalCRM/ui/src/shared/lib/hooks/useAppDispatch.ts + useAppSelector.ts
import { useDispatch, useSelector } from 'react-redux';
import type { AppDispatch, RootState } from '@/app/store';
export const useAppDispatch = useDispatch.withTypes<AppDispatch>();
export const useAppSelector = useSelector.withTypes<RootState>();
```

This is the only allowed `shared → app` edge, and it is type-only. Never use bare `useSelector` in slices (kopkocrm `RequireAuth.tsx` and `useAccess.ts` still do).

### 4.3 Slice selectors without importing `RootState`

```ts
// kopko_polishing/kopkocrm/ui/src/entities/User/model/slice/selectors.ts (excerpt)
type AuthRootState = { auth: AuthSchema };
export const getAuthUser = (state: AuthRootState) => state.auth.user;
export const getIsAuthenticated = (state: AuthRootState) => state.auth.isAuthenticated;
export const getAuthIsInitialized = (state: AuthRootState) => state.auth.isInitialized;
```

The entity declares the state it needs, so it never imports from `app`.

### 4.4 What goes where

| Data | Where |
|---|---|
| Anything from the server | RTK Query cache. **Do not** copy it into a slice |
| Session (user, isInitialized, sessionStatus) | `entities/User/model/slice/authSlice.ts` (not `app/store/slices`, as in Affini) |
| App-wide UI prefs (sidebar collapsed, theme mode) | `app/slices/ui` or a `shared/lib` hook + `localStorage` |
| Form state | AntD `Form` |
| One component's state | `useState` |

---

## 5. Routing

### 5.1 Route constants (Ulbi style)

```ts
// kopko_polishing/kopkocrm/ui/src/shared/const/router.ts (pattern)
export const AppRoutes = { MAIN: "main", LOGIN: "login", CUSTOMER_LIST: "customer_list", /* … */ } as const;
export type AppRoutesType = (typeof AppRoutes)[keyof typeof AppRoutes];
export const getRouteMain = () => "/";
export const getRouteLogin = () => "/login";
export const getRouteCustomerDetail = (id: string) => `/customers/${id}`;
```

Never hard-code a path string in a component. Use `navigate(getRouteCustomerDetail(id))`.

### 5.2 Route config with guard metadata

```tsx
// kopko_polishing/kopkocrm/ui/src/app/providers/router/config/routeConfig.tsx (excerpt)
export const routeConfig: Record<AppRoutesType, AppRoutesProps> = {
  [AppRoutes.LOGIN]: {
    path: getRouteLogin(), titleKey: "tabs.login",
    element: <LoginPage />, authOnly: false,
  },
  [AppRoutes.MAIN]: {
    path: getRouteMain(), element: <MainPage />, authOnly: true,
  },
  [AppRoutes.AUDIT_LOG]: {
    path: getRouteAuditLog(), titleKey: "tabs.audit",
    element: <AuditLogPage />, anyPermission: [CAP.AUDIT_READ],
  },
};
```

`AppRoutesProps` (`app/providers/router/types/AppRoutesProps.ts`) carries `authOnly`, `anyPermission`, `allPermissions` and `titleKey`. `AppRouter` maps the config to `<Route>` elements and wraps guarded ones in `<RequireAuth>`.

### 5.3 Lazy pages (rule: every page)

Ulbi style is `pages/X/ui/X.async.tsx` = `export const XAsync = lazy(() => import('./X'))`, re-exported from `index.ts`. kopkocrm does this for only 5 of 23 pages. Make it **all** pages. Prefetch on idle as `royalCRM/ui/src/app/router.tsx` does (`prefetchAuthenticatedRoutes` via `requestIdleCallback`). Add a `RouteLoadFailure` boundary for chunk-load errors after a deploy (`apple-tree/ui/src/app/preloadRecovery.ts`, `shared/ui/RouteLoadFailure`).

### 5.4 Guards

```tsx
// royalCRM/ui/src/widgets/RoleGuard/ui/RoleGuard.tsx
export const RoleGuard = ({ minRole, children, fallback }: Props) => {
  const user = useAppSelector((s) => s.user.current);
  if (!user || ROLE_RANK[user.role] < ROLE_RANK[minRole]) {
    return fallback ? <>{fallback}</> : <Navigate to={ROUTES.home} replace />;
  }
  return <>{children}</>;
};
```

```tsx
// kopko_polishing/kopkocrm/ui/src/entities/User/lib/access/Can.tsx
export function Can({ children, fallback = null, ...query }: CanProps) {
  const allowed = useAccess(query);       // { anyRole?, anyPermission?, allPermissions? }
  return <>{allowed ? children : fallback}</>;
}
// usage: <Can anyPermission={[CAP.INVOICE_VOID]}><VoidButton/></Can>
```

Guard rules:
1. Render **nothing or a spinner** while `!isInitialized`. Never redirect to `/login` before the boot probe finishes, or you get an infinite redirect flash (`Affini/ui/src/app/providers/router/ProtectedRoute.tsx` header).
2. On redirect to login, keep `?from=<encoded path>`. Use `replace`.
3. Gate on **permissions**, not role names. Generate permission codes from the backend catalog: `npm run gen:rbac` → `shared/config/rbacMatrix.generated.ts`, with a parity test in CI (kopkocrm, artancrm).
4. Frontend gating is UX only. The backend 403 is the security boundary.

---

## 6. Providers and app composition

```tsx
// kopko_polishing/kopkocrm/ui/src/app/App.tsx (lines 119-133)
function App() {
  return (
    <ErrorBoundary>
      <StoreProvider>
        <BrowserRouter>
          <ThemeProvider>
            <AuthProvider>
              <LayoutWrapper />
            </AuthProvider>
          </ThemeProvider>
        </BrowserRouter>
      </StoreProvider>
    </ErrorBoundary>
  );
}
```

Order: ErrorBoundary (outermost) → Store → Router → Theme (AntD `ConfigProvider` + `<App>`) → Auth (boot: refresh → `/me` → `isInitialized=true`) → layout and routes. `main.tsx` imports `@/shared/config/i18n/i18n` once, as a side effect, before render (`Affini/ui/src/main.tsx`).

---

## 7. Theming (AntD 6)

```tsx
// kopko_polishing/kopkocrm/ui/src/app/providers/ThemeProvider/ui/ThemeProvider.tsx
export function ThemeProvider({ children }: ThemeProviderProps) {
  const { isDarkMode, themeMode, setTheme, toggleTheme } = useTheme()
  const tokens = getThemeTokens(themeMode, isDarkMode)
  return (
    <ThemeContext.Provider value={{ isDarkMode, themeMode, setTheme, toggleTheme, tokens }}>
      <ConfigProvider
        theme={{
          algorithm: isDarkMode ? theme.darkAlgorithm : theme.defaultAlgorithm,
          token: {
            colorBgLayout: tokens.colorBgSidebar,
            colorBgContainer: tokens.colorBgContent,
            colorBgElevated: tokens.colorBgHeader,
          },
        }}
      >
        <App>{children}</App>
      </ConfigProvider>
    </ThemeContext.Provider>
  )
}
```

Additions taken from Affini (`Affini/ui/src/app/providers/ThemeProvider/ThemeProvider.tsx`, `src/shared/config/theme/{lightTheme,darkTheme}.ts`):
- `cssVar: { prefix: '<app>' }`, so tokens become CSS variables that CSS Modules can use (`var(--app-color-primary)`).
- Light and dark `ThemeConfig` objects live in `shared/config/theme`. **That is the only place hex literals are allowed.** This is enforced by an ESLint `no-restricted-syntax` raw-hex ban (`Affini/ui/eslint.config.js`, `RAW_HEX_SELECTORS`).
- Mobile touch targets: `controlHeight: 44` under the `md` breakpoint (`Grid.useBreakpoint()`).
- An AntD-6 deprecated-prop ban list (`ANTD_DEPRECATION_SELECTORS`: `Alert message`→`title`, `Space direction`→`orientation`, `destroyOnClose`→`destroyOnHidden`, …). Copy it as is.
- Sync AntD `locale` **and** the `dayjs` locale with the i18n language during render (`royalCRM/ui/src/app/App.tsx`, `ANTD_LOCALES` + `syncDayjsLocale`).
- A `ThemeSwitcher` feature toggles light/dark/system, stored in `localStorage` (kopkocrm `features/ThemeSwitcher`).

---

## 8. i18n

- Config file: `shared/config/i18n/i18n.ts`. It uses `HttpBackend` + `LanguageDetector` + `initReactI18next`, sets `supportedLngs` from `shared/const/languages.ts`, uses `defaultNS: 'common'` and lists namespaces explicitly (`kopkocrm/ui/src/shared/config/i18n/i18n.ts`).
- Files are `public/locales/{en,es,ru}/<namespace>.json`, **one namespace per domain** (`auth`, `invoice`, `nav`, …), not one giant file.
- Components call `useTranslation('invoice')` and `t('invoice.status.paid')`. **No string literals in JSX**, enforced by `i18n-lint missed` in pre-commit (`Affini/.husky/pre-commit`).
- CI gates (from Affini/artancrm `scripts/i18n-lint.mjs`): `missed` (literals), `unused` (dead keys), `parity` (every locale has every key).
- The root `App` uses `useTranslation(undefined, { useSuspense: false })` because it sits above the only `<Suspense>`. Otherwise you get a blank page during i18n boot (`royalCRM/ui/src/app/App.tsx`).
- The `LangSwitcher` feature calls `i18n.changeLanguage()` and also persists the choice to the backend user prefs when authed (`kopkocrm/ui/src/features/LangSwitcher/ui/LangSwitcher.tsx`).
- Cache-bust locale JSON per build (`__LOCALE_BUNDLE_VERSION__` define in `Affini/ui/src/shared/config/i18n/i18n.ts`).

---

## 9. Forms (AntD)

```tsx
// kopko_polishing/kopkocrm/ui/src/features/AuthByCredentials/ui/LoginForm/LoginForm.tsx (excerpt)
const [form] = Form.useForm<LoginFormValues>();
const [errorKey, setErrorKey] = useState<string | null>(null);
…
if (result.ok) {
  form.resetFields();
  dispatch(loggedIn(result.user));
  navigate(result.user.must_change_password ? getRouteChangePassword() : getRouteMain());
  return;
}
setErrorKey(loginErrorKey(result.error, Boolean(mfaCode)));   // → i18n key, not server text
```

Rules:
- `Form.useForm<Values>()` with a `Values` type in `model/types`.
- Validation goes in `rules` with i18n messages. Server field errors go through `form.setFields`.
- Prefer RTKQ mutation hooks (`const [create, { isLoading }] = useCreateXMutation()` → `await create(v).unwrap()`) over hand-written `isSubmitting` state.
- Submit buttons get `loading={isLoading}`. Disable double submit.

---

## 10. Testing

| Level | Tool | Where | Reference |
|---|---|---|---|
| Unit (selectors, lib, reducers) | Vitest | co-located `*.test.ts` | `kopkocrm/ui/src/entities/User/model/slice/selectors.test.ts` |
| Component / integration | Vitest + RTL + user-event + jsdom + **MSW** | co-located `*.test.tsx` | `Affini/ui/src/test/{setup.ts,msw/,renderWithProviders.tsx}` |
| Architecture guards | Vitest reading sources (`import.meta.glob(..., { query: '?raw' })`) | `features/fsdBoundaries.test.ts` | `kopkocrm/ui/src/features/fsdBoundaries.test.ts` |
| A11y | `vitest-axe` (`toHaveNoViolations`) | `test:a11y` | `Affini/ui` |
| Visual / docs | Storybook 10 | `shared/ui/**/X.stories.tsx` | `Affini/ui/.storybook` |
| E2E | Playwright | `e2e/*.spec.ts` | `apple-tree/ui/e2e` (41), `Affini/e2e` |

Rules:
- `renderWithProviders(ui, { route, preloadedState })` is the only way to render a connected component in tests. It wraps the store, MemoryRouter, i18n and ConfigProvider.
- Mock HTTP with **MSW handlers**, not by mocking RTKQ hooks. Affini allows `as any` in tests "for RTK Query mock returns". Avoid needing that.
- `vitest.config.ts` uses `mergeConfig(viteConfig, …)` so aliases match (`Affini/ui/vitest.config.ts`).
- The bar for a new feature PR: one happy-path RTL test plus one error-state test. Bug fix PRs add a regression test.

---

## 11. Lint, format, hooks, commits, CI

### 11.1 Scripts (template `package.json`)

```json
"scripts": {
  "dev": "vite",
  "build": "tsc -b && vite build",
  "typecheck": "tsc -b",
  "lint": "eslint . --max-warnings 0",
  "lint:fsd": "steiger src",
  "lint:unused": "knip",
  "lint:i18n": "node scripts/i18n-lint.mjs check",
  "format": "prettier --write .",
  "format:check": "prettier --check .",
  "test": "vitest run",
  "test:watch": "vitest",
  "test:e2e": "playwright test",
  "storybook": "storybook dev -p 6006",
  "prepare": "husky"
}
```

### 11.2 Prettier (rule: config committed)

Only apple-tree commits one. kopkocrm mixes `'` and `"` in the same repo because no config is committed. Template:

```json
{ "singleQuote": true, "printWidth": 100, "trailingComma": "all", "semi": true }
```

Add `eslint-config-prettier` so ESLint never fights the formatter.

### 11.3 Pre-commit

```bash
# Affini/.husky/pre-commit (core; adapt paths)
STAGED_UI=$(git diff --cached --name-only --diff-filter=ACMR | grep -E '^ui/.*\.(ts|tsx)$' || true)
[ -z "$STAGED_UI" ] && exit 0
cd "$(git rev-parse --show-toplevel)/ui"
npx lint-staged                      # "src/**/*.{ts,tsx}": ["prettier --write", "eslint --fix"]
exec node scripts/i18n-lint.mjs missed
```

Add `.husky/commit-msg`: `npx --no -- commitlint --edit "$1"`.

### 11.4 Commits (rule)

Conventional Commits, enforced by `@commitlint/config-conventional`. It formalises what Andrii already writes:

```
feat(Invoice): void an issued invoice from the detail page
fix(baseQuery): keep the session on a 5xx refresh
refactor(entities/User): move authSlice out of app/store
test(LoginForm): MFA code step shows the wrong-code error
```

- Scope = the FSD slice or the shared segment, **not** a planning ID like `feat(12-16)` or `fix(quick-261023-webnav)`. Those mean nothing to a teammate. Put the ticket ID in the footer: `Refs: TEAM-123`.
- One logical change per commit. PRs are squash-merged and the PR title is a valid conventional commit.

### 11.5 Branching (rule)

All of Andrii's solo repos push straight to `main` (`Affini/.github/workflows/lint-ui.yml` says so). **This team uses PRs:** `feat/TEAM-123-void-invoice` → PR → 1 approval (2 for `shared/api` and `app/`) → green CI → squash.

### 11.6 CI (GitHub Actions, one job per PR)

```yaml
name: ui-ci
on: { pull_request: { paths: ['ui/**'] }, push: { branches: [main] } }
concurrency: { group: ui-${{ github.ref }}, cancel-in-progress: true }
jobs:
  check:
    runs-on: ubuntu-latest
    defaults: { run: { working-directory: ui } }
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: { node-version: '22', cache: npm, cache-dependency-path: ui/package-lock.json }
      - run: npm ci
      - run: npm run typecheck
      - run: npm run lint
      - run: npm run lint:fsd
      - run: npm run format:check
      - run: npm run lint:unused
      - run: npm run test
      - run: npm run build
```

Lesson from Affini (`lint-ui.yml`): when one npm script chains gates with `&&`, the first red hides the others. Give each gate its own step, as above. Also run the workflow on `push: main` as well as PRs, so gates cannot silently stop running.

---

## 12. Good first tasks for juniors

Each task touches one slice and has a clear "done". Pair each with a reviewer from the Middle+ group.

| # | Task | Layer | Teaches |
|---|---|---|---|
| 1 | Add a missing i18n key / translation found by `lint:i18n` (es or ru) | `public/locales` | i18n namespaces, the parity gate |
| 2 | Create a presentational `shared/ui` component (e.g. `StatusDot`, `EmptyState`) with a story and a test | `shared/ui` | Segments, `index.ts`, Storybook, tokens instead of hex |
| 3 | Add an entity UI chip (e.g. `entities/Invoice/ui/InvoiceStatusTag`, modelled on `Affini/ui/src/entities/Event/ui/EventStatusTag.tsx`) | `entities` | Public API, i18n labels, AntD `Tag` presets |
| 4 | Add a read-only endpoint to an existing entity API with `providesTags`, plus an MSW handler and a test | `entities/X/api` | RTK Query, tags, MSW |
| 5 | Make a non-lazy page lazy (`X.async.tsx`) and add it to the idle prefetch list | `pages`, `app` | Code splitting, route config |
| 6 | Add a new route: `getRouteX()`, `AppRoutes.X`, `routeConfig` entry with `titleKey` and `anyPermission` | `shared/const`, `app` | Routing, guards, RBAC codes |
| 7 | Replace inline `style={{…}}` blocks in one component with a CSS Module using token variables | any `ui/` | Styling rules |
| 8 | Fix one steiger / boundaries violation (deep import → public API) | any | FSD import rules |
| 9 | Write a simple feature: a confirm-and-mutate button (e.g. `ArchiveCustomer`) using `useXMutation` + `App.useApp().modal.confirm` | `features` | Feature vs entity, mutations, invalidation, toasts |
| 10 | Add a Playwright smoke test for a page (open, see heading, no console errors) | `e2e` | E2E setup |

Avoid giving juniors anything in `shared/api/baseQuery.ts`, the auth slice or the router guards until they have done about 5 tasks from the list.

---

## 13. Anti-patterns seen in the projects (do not repeat)

| # | Anti-pattern | Where it shows up | Do instead |
|---|---|---|---|
| 1 | **Giant components.** 4,533 lines (`Affini/ui/src/features/MemberOnboarding/MemberOnboarding.tsx`), 4,251 (`pages/admin/TagGraphPage.tsx`), a 2,518-line `AppRouter.tsx`. Affini has 39 files over 800 lines, royalCRM 8, apple-tree 7 | Affini, royalCRM, apple-tree | Soft limit 300 lines per component. Split into `ui/` subcomponents and `lib/` hooks. Make it a review blocker over 500 |
| 2 | **Inline styles everywhere:** about 2,000 `style={{` in Affini, about 830 in royalCRM | Affini, royalCRM, kopkocrm | AntD props/tokens, then CSS Modules (`apple-tree`, `teens` do this) |
| 3 | **Comment bloat with planning IDs** ("Phase 37.2.1 plan 04 (D-37.2.1-05) …"). 10–30 line comments on a tag or route; the Affini `lint-ui.yml` is mostly comments | Affini, royalCRM, kopkocrm | Comments explain *why* in 1–3 lines. History goes in git and PRs. No ticket/phase IDs in code |
| 4 | **No public API or deep imports** (`@/entities/news/api`, 106 times). Pages left unbarrelled on purpose | teensformigrants, Affini pages | `index.ts` everywhere, enforced by lint |
| 5 | **Layer-only lint** (whole layer = one element), so feature→feature imports pass | `royalCRM/ui/eslint.config.js` | apple-tree's per-slice `capture` config |
| 6 | **Disabling the FSD linter instead of fixing the code** (7 steiger rules `off`, steiger run with `|| true`) | `Affini/ui/steiger.config.js` | Start a new repo with all rules on. Baseline with exact paths, never globs |
| 7 | **Developing in iCloud Drive:** watcher-based tools see 0 files, and duplicates appear (`package 2.json`, `website 2.json`, `robots 2.ts`, `node_modules 2`) | all repos | Clone into a normal folder |
| 8 | **Copy-pasted infrastructure between projects** (`tryRefresh` is nearly identical in royalCRM and apple-tree; kopkocrm is a fork of artancrm, with `CLAUDE.md` still saying "SKUWare WMS … React 18") | royalCRM, apple-tree, kopkocrm | One team template repo. Later, a small internal package for `shared/api` + `shared/lib` |
| 9 | **Tokens in `localStorage`**, plus storage key strings duplicated in a widget (`'royal:auth:access'` in `widgets/AuthGuard`) | royalCRM, apple-tree | Access token in memory, refresh token in an httpOnly cookie. Keys only in `shared/const/storageKeys.ts` |
| 10 | **Session slice in `app/store/slices/authSlice.ts`** next to `entities/User/model/slice` | Affini | Session state belongs in `entities/User/model` (kopkocrm) |
| 11 | **Singleton store + a reducer map rebuilt by hand in tests** | `Affini/ui/src/test/renderWithProviders.tsx` | A `createReduxStore(preloaded)` factory |
| 12 | **Inconsistent code splitting** (5 of 23 pages lazy) | kopkocrm | Every page lazy, via `.async.tsx` |
| 13 | **A `lint` script with no ESLint installed**, or no linter at all | skutickr, yt-sync, teensformigrants, os-crm | The template ships ESLint, Prettier, husky and CI from commit 1 |
| 14 | **No committed Prettier config**, so quote styles are mixed in one repo | kopkocrm, royalCRM | `.prettierrc.json` + `format:check` in CI |
| 15 | **Version drift and mixed pinning** (Vite 7 vs 8, TS 5.7→7.0, RRD 7 vs RR 8, exact pins vs carets) | across projects | One template. Caret ranges + lockfile. Renovate/Dependabot weekly, grouped |
| 16 | **Mixed slice casing** (camelCase/kebab-case/PascalCase) | teens, food4sure | PascalCase |
| 17 | **Bare `useSelector`** instead of typed hooks | kopkocrm `RequireAuth.tsx`, `useAccess.ts` | `useAppSelector` |
| 18 | **`any` in production code** (Affini 17 files, apple-tree 8) and no `noUncheckedIndexedAccess` anywhere | most | `no-explicit-any: error` outside tests. Turn on `noUncheckedIndexedAccess` in the template |
| 19 | **Direct push to `main`, planning IDs as commit scopes** | all | PR flow + commitlint (§11) |
| 20 | **One 500-line `rtkApi.ts` holding every endpoint** | `os-crm/ui/src/shared/api/rtkApi.ts` | `injectEndpoints` per entity |

---

## 14. Things to borrow, by project

- **Affini/ui:** AntD-6 deprecation + raw-hex ESLint bans, knip, i18n lint and parity scripts, MSW + `renderWithProviders`, vitest-axe, Storybook harness, the husky pre-commit, a separate CI step per gate.
- **apple-tree/ui:** eslint-plugin-boundaries with slice isolation, `no-restricted-imports` to keep heavy libraries (antd) off public pages, a single date-formatting module (dayjs ban elsewhere), CSS Modules + own `shared/ui` kit, `check:bundle` budget, Playwright suite, chunk-load recovery.
- **royalCRM/ui:** single-flight `tryRefresh` with three outcomes, `skipReauth`, idle route prefetch, AntD + dayjs locale sync, `Accept-Language` header.
- **kopkocrm/ui and artancrm/ui:** Ulbi-style `routeConfig` + `AppRoutesProps` + `RequireAuth`, in-memory `tokenManager`, `getErrorCode`, `Can` / `useAccess`, generated RBAC matrix with a parity test, `fsdBoundaries.test.ts`, the `createReduxStore` factory with sanitized DevTools.
- **artancrm/mobile-app:** FSD for React Native (`core/` instead of `app/`, `screens/` instead of `pages/`), the same RTK Query layer as web, `expo-secure-store` for the access token.
