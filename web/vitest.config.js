import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import resolveRenamedToTypeScript from './build-tools/resolveRenamedToTypeScript.js';

export default defineConfig({
  plugins: [resolveRenamedToTypeScript(), react()],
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
      // The floor: just under the numbers on 2026-12-24. Raise it as coverage grows; never lower it.
      thresholds: { statements: 78.5, branches: 71, functions: 72, lines: 82 },
    },
  },
});
