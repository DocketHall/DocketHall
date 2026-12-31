import path from 'node:path';
import { Linter } from 'eslint';
import { expect, it } from 'vitest';
import moduleFolders from '../../../eslint-rules/moduleFolders.js';
import { WEB_ROOT } from '../sourceFiles.js';

function problems(file, code) {
  const config = /** @type {any} */ ({
    files: ['**/*.{js,jsx,ts,tsx}'],
    plugins: { local: { rules: { 'module-folders': moduleFolders } } },
    rules: { 'local/module-folders': ['error', { allowed: { reservations: ['calendar'] } }] },
  });
  return new Linter({ cwd: WEB_ROOT }).verify(code, [config], path.join(WEB_ROOT, 'src', file)).map((m) => m.message);
}

const FORMS = {
  import: (address) => `import a from '${address}';`,
  export: (address) => `export { a } from '${address}';`,
  'export all': (address) => `export * from '${address}';`,
  'lazy import': (address) => `const load = () => import('${address}');`,
  glob: (address) => `const found = import.meta.glob('${address}');`,
};

it.each([
  ['modules/spots/index.js', 'import', '../gallery/a.js'],
  ['modules/spots/tabs/a.js', 'export', '../../gallery/a.js'],
  ['modules/spots/index.js', 'export all', '../gallery/a.js'],
  ['modules/permits/index.js', 'import', '../licensing/a.js'],
  ['core/a.js', 'lazy import', '../modules/gallery/a.js'],
  ['public/home/a.js', 'import', '../../modules/gallery/a.js'],
  ['admin/users/a.js', 'import', '../../modules/gallery/a.js'],
  ['home.js', 'import', './modules/gallery/a.js'],
])('%s may not have an %s of %s', (file, form, address) => {
  expect(problems(file, FORMS[form](address))).toEqual([expect.stringMatching(/^This imports from modules\//)]);
});

it.each([
  ['core/shell/a.js', 'lazy import', '../../admin/users/a.js'],
  ['modules/spots/index.js', 'import', '../../admin/users/a.js'],
  ['public/home/a.js', 'export', '../../admin/users/a.js'],
  ['home.jsx', 'import', './admin/routes.js'],
])('%s may not have an %s of %s', (file, form, address) => {
  expect(problems(file, FORMS[form](address))).toEqual([expect.stringMatching(/^This imports from admin\//)]);
});

it.each([
  ['main.jsx', 'import', './admin/routes.js'],
  ['main.tsx', 'import', './admin/routes.js'],
  ['admin/routes.js', 'lazy import', './users/a.js'],
  ['admin/users/a.js', 'import', '../../core/a.js'],
  ['modules/spots/tabs/a.js', 'import', '../b.js'],
  ['modules/spots/tabs/a.js', 'import', '../../../core/c.js'],
  ['modules/spots/tabs/a.js', 'lazy import', '../../../public/d.js'],
  ['modules/reservations/index.js', 'import', '../calendar/a.js'],
  ['core/registry.js', 'glob', '../modules/*/index.jsx'],
])('%s may have an %s of %s', (file, form, address) => {
  expect(problems(file, FORMS[form](address))).toEqual([]);
});
