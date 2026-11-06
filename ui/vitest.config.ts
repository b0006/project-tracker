import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import path from 'node:path'

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    // Node 25+ ships its own global localStorage, which shadows jsdom's and breaks the
    // theme tests ("Cannot read properties of undefined (reading 'clear')").
    execArgv: ['--no-experimental-webstorage'],
  },
})
