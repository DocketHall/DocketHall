/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { randomBytes } from 'node:crypto';
import { expect, it } from 'vitest';
import { checkDownloads } from '../../../build-tools/downloadLimits.js';

/** Text that gzip cannot make smaller than about `kB`. */
const text = (kB) => randomBytes(kB * 750).toString('base64');
const chunk = (fileName, kB, more = {}) => ({ type: 'chunk', fileName, code: text(kB), imports: [], ...more });
const build = (...files) => Object.fromEntries(files.map((file) => [file.fileName, file]));
const limits = { start: { 'index.html': 30 }, later: 20 };

it('counts what a page loads at once, and not what it may load later', () => {
  const bundle = build(
    chunk('main.js', 5, { isEntry: true, facadeModuleId: '/web/index.html', imports: ['shared.js'], dynamicImports: ['page.js'], viteMetadata: { importedCss: new Set(['main.css']) } }),
    chunk('shared.js', 10, { imports: ['main.js'] }),
    { type: 'asset', fileName: 'main.css', source: text(3) },
    chunk('page.js', 15),
  );
  const { start, over } = checkDownloads(bundle, limits);
  expect(start['index.html']).toBeGreaterThan(13);
  expect(start['index.html']).toBeLessThan(20);
  expect(over).toEqual([]);
});

it('says which page or file is too large', () => {
  const bundle = build(
    chunk('main.js', 25, { isEntry: true, facadeModuleId: '/web/index.html', imports: ['shared.js'] }),
    chunk('shared.js', 25),
    chunk('page.js', 40),
  );
  expect(checkDownloads(bundle, limits).over).toEqual([
    expect.stringMatching(/^index\.html needs \d+ kB before it shows anything \(limit 30\)$/),
    expect.stringMatching(/^page\.js is \d+ kB \(limit 20\)$/),
  ]);
});
