import { configureStore } from '@reduxjs/toolkit'
import { setupListeners } from '@reduxjs/toolkit/query'
import { rtkApi } from '@/shared/api'
import { authReducer } from '@/entities/User'
import { devToolsOptions } from './devTools'

export const store = configureStore({
  reducer: {
    auth: authReducer,
    [rtkApi.reducerPath]: rtkApi.reducer,
  },
  middleware: (gDM) => gDM().concat(rtkApi.middleware),
  // Off in production builds; redacted in development (WR-UI-05).
  devTools: devToolsOptions(import.meta.env.DEV),
})

setupListeners(store.dispatch)

export type RootState = ReturnType<typeof store.getState>
export type AppDispatch = typeof store.dispatch
