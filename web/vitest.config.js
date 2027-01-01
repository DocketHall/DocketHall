import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';
import react, { reactCompilerPreset } from '@vitejs/plugin-react';
import babel from '@rolldown/plugin-babel';
import resolveRenamedToTypeScript from './build-tools/resolveRenamedToTypeScript.js';

export default defineConfig({
  // The compiler runs here too, so tests exercise what ships.
  plugins: [resolveRenamedToTypeScript(), react(), babel({ presets: [reactCompilerPreset()] })],
  // Every component is tested inside the router, as on the site.
  resolve: { alias: [{ find: /^@testing-library\/react$/, replacement: fileURLToPath(new URL('./src/test/library.jsx', import.meta.url)) }] },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './src/test/setup.js',
    coverage: {
      provider: 'v8',
      // Every source file counts, including those no test imports.
      include: ['src/**/*.{js,jsx,ts,tsx}'],
      exclude: ['src/**/*.test.{js,jsx,ts,tsx}', 'src/**/*.d.ts', 'src/test/**'],
      reporter: ['text-summary'],
      // The floor: just under the numbers on 2027-01-01. Raise it as coverage grows; never lower it.
      thresholds: { statements: 86.5, branches: 77.5, functions: 87, lines: 93 },
    },
  },
});
