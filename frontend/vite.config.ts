import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function emitMaplibreWorker(): Plugin {
  return {
    name: 'emit-maplibre-worker',
    apply: 'build',
    generateBundle() {
      const workerSrc = path.resolve(__dirname, 'node_modules/maplibre-gl/dist/maplibre-gl-worker.mjs');
      this.emitFile({
        type: 'asset',
        fileName: 'assets/maplibre-gl-worker.mjs',
        source: fs.readFileSync(workerSrc),
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), emitMaplibreWorker()],
  optimizeDeps: {
    exclude: ['maplibre-gl'],
  },
  build: {
    chunkSizeWarningLimit: 1100,
    rollupOptions: {
      output: {
        manualChunks: {
          leaflet: ['leaflet'],
          icons: ['lucide-react'],
        },
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
});
