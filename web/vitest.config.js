import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './src/test/setup.js',
    coverage: {
      provider: 'v8',
      // Every source file counts, including those no test imports.
      include: ['src/**/*.{js,jsx}'],
      exclude: ['src/**/*.test.{js,jsx}', 'src/test/**'],
      reporter: ['text-summary'],
      // The floor: just under the numbers on 2026-12-22. Raise it as coverage grows; never lower it.
      thresholds: { statements: 72, branches: 66, functions: 61, lines: 76 },
    },
  },
});
