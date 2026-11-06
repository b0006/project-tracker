const BASE = (import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8100').replace(/\/$/, '')

export const API_BASE_URL = BASE

export function api(path: string): string {
  const p = path.startsWith('/') ? path : `/${path}`
  return `${BASE}/api/v1${p}`
}
