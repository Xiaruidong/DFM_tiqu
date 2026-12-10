import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'path'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': resolve(__dirname, 'src')
    }
  },
  server: {
    port: 3001,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, '/api')
      }
    }
  },
  build: {
    outDir: 'dist',
    sourcemap: true,
    rollupOptions: {
      output: {
        // 不要手工把 vue / element-plus 拆成独立 chunk：element-plus 依赖 vue，
        // 手工分块会让 vue chunk 晚于 element-plus 初始化，生产构建页面白屏
        // （ReferenceError: Cannot access '...' before initialization）
        manualChunks: undefined
      }
    }
  }
})
