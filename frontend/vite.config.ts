import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: './',
  server: {
    port: 5173,
    strictPort: true,
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false,
    rollupOptions: {
      output: {
        manualChunks: {
          codemirror: [
            '@codemirror/state',
            '@codemirror/view',
            '@codemirror/commands',
            '@codemirror/language',
            '@codemirror/search',
            '@codemirror/lang-json',
            '@codemirror/lang-xml',
            '@codemirror/lang-html',
            '@codemirror/lang-javascript',
            '@codemirror/theme-one-dark',
          ],
          react: ['react', 'react-dom', 'zustand'],
        },
      },
    },
  },
});
