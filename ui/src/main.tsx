import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { captureFragmentToken } from '@/shared/lib/hooks'

// Before React starts: an auth link's token leaves the URL before any later script can read it.
captureFragmentToken()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>
)
