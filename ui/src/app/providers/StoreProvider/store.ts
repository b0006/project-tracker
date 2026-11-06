import { configureStore } from '@reduxjs/toolkit'
import { setupListeners } from '@reduxjs/toolkit/query'
import { rtkApi } from '@/shared/api'
import { authReducer } from '@/entities/User'

export const store = configureStore({
  reducer: {
    auth: authReducer,
    [rtkApi.reducerPath]: rtkApi.reducer,
  },
  middleware: (gDM) => gDM().concat(rtkApi.middleware),
})

setupListeners(store.dispatch)

export type RootState = ReturnType<typeof store.getState>
export type AppDispatch = typeof store.dispatch
