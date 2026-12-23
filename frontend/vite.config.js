import { fileURLToPath, URL } from 'node:url'

import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig(({ command, isPreview }) => ({
  // GitHub Pages는 https://hobeori.github.io/DANGDANGTRIP/ 아래에서 열린다. 개발 서버는 그대로 / 를 쓴다.
  // 저장소 이름과 대소문자까지 같아야 한다.
  base: command === 'build' || isPreview ? '/DANGDANGTRIP/' : '/',
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
}))
