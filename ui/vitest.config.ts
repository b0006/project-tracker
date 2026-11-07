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
    // node_modules is a symlink to node_modules.nosync (iCloud: keep deps out of sync);
    // vitest only skips the literal name, so exclude the real directory too.
    include: ['src/**/*.{test,spec}.{ts,tsx}'],
    exclude: ['**/node_modules/**', '**/*.nosync/**', 'dist/**'],
    // Node 25+ ships its own global localStorage, which shadows jsdom's and breaks the
    // theme tests ("Cannot read properties of undefined (reading 'clear')").
    execArgv: ['--no-experimental-webstorage'],
  },
})
