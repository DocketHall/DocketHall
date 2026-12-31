/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import { gzipSync } from 'node:zlib';

/**
 * How much a browser may have to fetch, in kB as sent (gzip). A build over a limit fails, and CI builds
 * every pull request. Raise one only for something people need, and first see what could load later.
 */
const LIMITS = {
  /** Scripts and styles that a page needs before it shows anything. */
  start: { 'index.html': 220, 'app.html': 220 },
  /** Any one file that is fetched later, such as a screen. */
  later: 60,
};

const kB = (source) => gzipSync(source).length / 1000;

/** Everything `name` loads at once: itself, what it imports, and their styles. */
function loadedWith(bundle, name, found = new Set()) {
  if (found.has(name) || !bundle[name]) return found;
  found.add(name);
  for (const css of bundle[name].viteMetadata?.importedCss ?? []) if (bundle[css]) found.add(css);
  for (const next of bundle[name].imports ?? []) loadedWith(bundle, next, found);
  return found;
}

/** What each page takes to start, and what is over its limit, in words. */
export function checkDownloads(bundle, limits = LIMITS) {
  const size = (name) => kB(bundle[name].type === 'chunk' ? bundle[name].code : bundle[name].source);
  const start = {};
  const atStart = new Set();
  for (const page of Object.keys(limits.start)) {
    const entry = Object.values(bundle).find((file) => file.isEntry && file.facadeModuleId?.endsWith(`/${page}`));
    if (!entry) throw new Error(`The build has no page ${page}`);
    const files = [...loadedWith(bundle, entry.fileName)];
    files.forEach((name) => atStart.add(name));
    start[page] = files.reduce((sum, name) => sum + size(name), 0);
  }
  const over = Object.entries(start).filter(([page, total]) => total > limits.start[page])
    .map(([page, total]) => `${page} needs ${total.toFixed(0)} kB before it shows anything (limit ${limits.start[page]})`);
  for (const name of Object.keys(bundle)) {
    if (!/\.(js|css)$/.test(name) || atStart.has(name)) continue;
    if (size(name) > limits.later) over.push(`${name} is ${size(name).toFixed(0)} kB (limit ${limits.later})`);
  }
  return { start, over };
}

/** Fails the build when it is over a limit. */
export default function downloadLimits() {
  return {
    name: 'download-limits',
    apply: 'build',
    writeBundle(_, bundle) {
      const { start, over } = checkDownloads(bundle);
      for (const [page, total] of Object.entries(start)) this.info(`${page}: ${total.toFixed(0)} kB to start`);
      if (over.length) this.error(`Too much to download (see build-tools/downloadLimits.js):\n${over.join('\n')}`);
    },
  };
}
