import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { resolve } from 'path';

const PUBLIC_ENTRIES = new Set([
  resolve(__dirname, 'src/home.jsx'),
  resolve(__dirname, 'src/portal.jsx'),
  resolve(__dirname, 'src/code.jsx'),
]);

const publicReachable = new Set();

function trackPublicChunksPlugin() {
  return {
    name: 'track-public-chunks',
    buildEnd() {
      publicReachable.clear();
      const queue = [];
      for (const id of this.getModuleIds()) {
        if (PUBLIC_ENTRIES.has(id)) {
          publicReachable.add(id);
          queue.push(id);
        }
      }
      while (queue.length > 0) {
        const cur = queue.pop();
        const info = this.getModuleInfo(cur);
        if (!info) continue;
        for (const dep of [...(info.importedIds || []), ...(info.dynamicallyImportedIds || [])]) {
          if (!publicReachable.has(dep)) {
            publicReachable.add(dep);
            queue.push(dep);
          }
        }
      }
    },
    generateBundle(_, bundle) {
      for (const htmlName of ['index.html', 'portal.html', 'code.html']) {
        const asset = bundle[htmlName];
        if (asset && typeof asset.source === 'string' && asset.source.includes('/assets/app/')) {
          this.error(`Public entrypoint ${htmlName} must not reference auth-gated /assets/app/ chunks`);
        }
      }
    },
  };
}

export default defineConfig({
  plugins: [
    react({
      babel: {
        plugins: ['babel-plugin-react-compiler'],
      },
    }),
    trackPublicChunksPlugin(),
  ],
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    rollupOptions: {
      input: {
        main: resolve(__dirname, 'index.html'),
        app: resolve(__dirname, 'app.html'),
        portal: resolve(__dirname, 'portal.html'),
        code: resolve(__dirname, 'code.html'),
      },
      output: {
        manualChunks(id) {
          if (
            id.includes('/node_modules/react/')
            || id.includes('/node_modules/react-dom/')
            || id.includes('/node_modules/scheduler/')
          ) {
            return 'vendor-react';
          }
          if (
            id.includes('/node_modules/react-markdown/')
            || id.includes('/node_modules/remark-')
            || id.includes('/node_modules/rehype-')
            || id.includes('/node_modules/unified/')
            || id.includes('/node_modules/micromark')
            || id.includes('/node_modules/mdast')
            || id.includes('/node_modules/hast')
          ) {
            return 'vendor-markdown';
          }
          return undefined;
        },
        entryFileNames: (chunkInfo) =>
          chunkInfo.name === 'app' ? 'assets/app/[name]-[hash].js' : 'assets/[name]-[hash].js',
        chunkFileNames: (chunkInfo) => {
          const ids = chunkInfo.moduleIds || [];
          const hasPublic = ids.some(
            (id) =>
              publicReachable.has(id) ||
              id.includes('preload-helper') ||
              id.includes('/src/home.jsx') ||
              id.includes('/src/portal.jsx') ||
              id.includes('/src/code.jsx') ||
              id.includes('/src/public/') ||
              id.includes('node_modules')
          );
          const hasInternalModule = ids.some(
            (id) => id.includes('/src/modules/') || id.includes('/src/core/')
          );
          if (hasInternalModule && !hasPublic) {
            return 'assets/app/[name]-[hash].js';
          }
          return 'assets/[name]-[hash].js';
        },
      },
    },
  },
});
