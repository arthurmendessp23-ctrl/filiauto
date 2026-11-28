import { defineConfig } from 'vite'

export default defineConfig({
  server: {
    host: '0.0.0.0',
    port: 8769,
    allowedHosts: ['127.0.0.1', 'localhost', 'frontend'],
    watch: {usePolling: true, interval: 1000},
    proxy: {
      '/robots.txt': { target: 'http://backend:8000', changeOrigin: false },
      '/api': { target: 'http://backend:8000', changeOrigin: false },
    },
  },
})
