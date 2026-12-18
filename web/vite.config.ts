import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { cpSync } from 'node:fs'

export default defineConfig({
  build: { target: 'esnext' },
  plugins: [
    vue(),
    {
      name: 'bundle-pdf-fonts',
      writeBundle(options) {
        // 阅读本地文件时不访问第三方 CDN。随构建产物一并分发字形映射和许可。
        for (const asset of ['cmaps', 'standard_fonts', 'LICENSE']) {
          cpSync('node_modules/pdfjs-dist/' + asset, options.dir + '/pdfjs/' + asset, {
            recursive: true,
          })
        }
      },
    },
  ],
  server: { proxy: { '/api': 'http://127.0.0.1:8765' } },
})
