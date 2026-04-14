import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  build: {
    chunkSizeWarningLimit: 1000,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules/react-dom') || id.includes('node_modules/react-router-dom') || id.includes('node_modules/react/')) {
            return 'vendor-react'
          }

          if (id.includes('node_modules/three/')) {
            return 'vendor-three-core'
          }

          if (id.includes('node_modules/@react-three/fiber')) {
            return 'vendor-r3f'
          }

          if (id.includes('node_modules/@react-three/drei') || id.includes('node_modules/three-stdlib')) {
            return 'vendor-r3f-drei'
          }

          if (id.includes('node_modules/zustand')) {
            return 'vendor-state'
          }
        },
      },
    },
  },
})

