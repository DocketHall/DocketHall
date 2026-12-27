/* Finds the app's source files, for the rules in ./rules. */
import { readdirSync, readFileSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';
import { vi } from 'vitest';

// A test that reads every file takes longer than the usual 5 seconds on a busy machine.
vi.setConfig({ testTimeout: 60_000 });

export const WEB_ROOT = resolve(import.meta.dirname, '../..');
const SRC = join(WEB_ROOT, 'src');

function walk(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = join(dir, entry.name);
    if (entry.isDirectory()) return entry.name === '__tests__' || full === join(SRC, 'test') ? [] : walk(full);
    return /\.(jsx|tsx|ts)$/.test(entry.name) ? [full] : [];
  });
}

/** Every source file, as { rel: 'src/core/example.ts', text }. Test code is left out. */
export const webSources = () => walk(SRC).map((full) => ({ rel: relative(WEB_ROOT, full), text: readFileSync(full, 'utf8') }));

/** Those with components in them. */
export const componentSources = () => webSources().filter(({ rel }) => !rel.endsWith('.ts'));

/** A file under web/, such as 'app.html', as text. */
export const readWebFile = (path) => readFileSync(join(WEB_ROOT, path), 'utf8');

/** app.css with the files it imports put in place, in cascade order. */
export const readStylesheet = () =>
  readWebFile('app.css').replace(/^@import '\.\/([^']+)';$/gm, (_, path) => readWebFile(path));
