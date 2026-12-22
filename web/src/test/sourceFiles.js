/* Finds the app's source files, for the rules in ./rules. */
import { readdirSync, readFileSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';

export const WEB_ROOT = resolve(import.meta.dirname, '../..');
const SRC = join(WEB_ROOT, 'src');

function walk(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = join(dir, entry.name);
    if (entry.isDirectory()) return entry.name === '__tests__' || full === join(SRC, 'test') ? [] : walk(full);
    return /\.(jsx|tsx)$/.test(entry.name) ? [full] : [];
  });
}

/** Every component file, as { rel: 'src/core/Example.jsx', text }. Test code is left out. */
export function componentSources() {
  return walk(SRC).map((full) => ({ rel: relative(WEB_ROOT, full), text: readFileSync(full, 'utf8') }));
}

/** A file under web/, such as 'app.css', as text. */
export const readWebFile = (path) => readFileSync(join(WEB_ROOT, path), 'utf8');
