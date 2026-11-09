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
    // AntD Drawer/Modal tests take 1–3 s each and hit the 5 s default when the full suite runs
    // under load (seen in Phase 5.2's full runs: DocsPage, PhaseEditor, EditDoc). A slow test
    // still fails, just not on scheduler noise.
    testTimeout: 15_000,
  },
})
