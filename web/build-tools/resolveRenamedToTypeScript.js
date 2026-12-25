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

import { existsSync } from 'node:fs';
import path from 'node:path';

const RENAMED = { '.js': ['.ts', '.tsx'], '.jsx': ['.tsx', '.ts'] };

/**
 * Lets `./Thing.jsx` find `Thing.tsx`, so renaming a file to TypeScript does not edit its importers.
 * tsc already reads imports this way. It covers imports, `vi.mock` and the script tags of the HTML pages.
 */
export default function resolveRenamedToTypeScript() {
  const root = path.resolve(import.meta.dirname, '..');
  const src = path.join(root, 'src') + path.sep;
  return {
    name: 'resolve-renamed-to-typescript',
    enforce: /** @type {const} */ ('pre'),
    resolveId(source, importer) {
      const [id, ...query] = source.split('?');
      const extension = path.extname(id);
      if (!(extension in RENAMED)) return null;
      let file;
      if (id.startsWith('.')) {
        if (!importer) return null;
        file = path.resolve(path.dirname(importer.split('?')[0]), id);
      } else {
        // An HTML page names its script from the web folder: /src/home.jsx.
        file = id.startsWith('/src/') ? path.join(root, id) : id;
      }
      if (!file.startsWith(src) || existsSync(file)) return null;
      const stem = file.slice(0, -extension.length);
      const found = RENAMED[extension].map((other) => stem + other).find((other) => existsSync(other));
      return found ? [found, ...query].join('?') : null;
    },
  };
}
