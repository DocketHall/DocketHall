import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { resolve } from 'path';

export default defineConfig({
  plugins: [
    react({
      babel: {
        plugins: ['babel-plugin-react-compiler'],
      },
    }),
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
              id.includes('/src/home.jsx') ||
              id.includes('/src/portal.jsx') ||
              id.includes('/src/code.jsx') ||
              id.includes('/src/public/') ||
              id.includes('/src/modules/complaints/constants.jsx') ||
              id.includes('/src/modules/permits/paymentUrl.js') ||
              id.includes('BlogPublicTab') ||
              id.includes('GalleryPublicTab') ||
              id.includes('CodeLibraryViewer') ||
              id.includes('codeHelpers') ||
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
