import { defineConfig } from 'vite'
export default defineConfig({
  base: './',
  build: { target: 'es2022', assetsDir: 'assets', cssCodeSplit: true,
    rollupOptions:{output:{manualChunks(id){
     if(id.includes('node_modules/zrender'))return 'renderer'
     if(id.includes('node_modules/echarts'))return 'charts'
     if(id.includes('node_modules/react'))return 'react'
    }}}
  },
})
