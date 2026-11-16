import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
export default defineConfig(({ command }) => ({
  plugins: [vue()], base: command === 'build' ? '/static/vue/' : '/',
  build: { outDir: '../groupmeet/static/vue', emptyOutDir: true },
  server: { fs: { allow: ['..'] }, proxy: {
    '/api': 'http://127.0.0.1:5000',
    '/attachments': 'http://127.0.0.1:5000',
    '/meeting-assets': 'http://127.0.0.1:5000',
    '/static/images': 'http://127.0.0.1:5000',
    '/backend': { target: 'http://127.0.0.1:5000', rewrite: path => path.replace(/^\/backend/, '') }
  } }
}))
