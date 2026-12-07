import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// 桥接层地址：默认 127.0.0.1:8187（start_studio.cmd），可用环境变量覆盖，
// 避免有人改了 webui/config.py 里的 STUDIO_PORT 后前端代理静默失效
const BRIDGE_TARGET = process.env.STUDIO_BRIDGE_URL ?? 'http://127.0.0.1:8187'

// 开发代理：前端统一用相对路径 /api/**，由 Vite 转发到桥接层
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    host: '127.0.0.1',
    port: Number(process.env.STUDIO_DEV_PORT ?? 5173),
    strictPort: true,
    proxy: {
      '/api': {
        target: BRIDGE_TARGET,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
})
