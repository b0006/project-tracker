import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'node:path'

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    // Allow any Host header. The dev server is bound to 127.0.0.1 on the docker
    // host (see docker-compose.yml), so only the local reverse proxy (nginx)
    // can reach it — no external attack surface.
    allowedHosts: true,
    watch: {
      usePolling: true, // docker-friendly bind-mounts
    },
    // Pin the HMR websocket so reconnect after tab-background always knows
    // where to land. Without this, Vite auto-detects based on window.location,
    // which can drift when the browser backgrounds the tab and triggers full
    // page reloads on reconnect. VITE_HMR_HOST/PORT env vars override when set
    // (e.g. behind a reverse proxy on the server).
    hmr: {
      host: process.env.VITE_HMR_HOST ?? 'localhost',
      port: Number(process.env.VITE_HMR_PORT ?? 5173),
    },
  },
})
