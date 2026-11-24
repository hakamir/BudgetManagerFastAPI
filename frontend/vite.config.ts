import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from "@tailwindcss/vite";
import path from "path";

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue(), tailwindcss()],
  server: {
    watch: {
      usePolling: true,
    }
  },
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname, './src'),
      '@components': path.resolve(import.meta.dirname, './src/components'),
      '@composables': path.resolve(import.meta.dirname, './src/composables'),
      '@directives': path.resolve(import.meta.dirname, './src/directives'),
      '@assets': path.resolve(import.meta.dirname, './src/assets'),
      '@stores': path.resolve(import.meta.dirname, './src/stores'),
      '@views': path.resolve(import.meta.dirname, './src/views'),
      '@api': path.resolve(import.meta.dirname, './src/api'),
      '@utils': path.resolve(import.meta.dirname, './src/utils'),
      '@router': path.resolve(import.meta.dirname, './src/router'),
    }
  }
})
