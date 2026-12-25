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

// Checks the whole app as before, then again with `strict`, where only errors in .ts and .tsx files count.
// A converted file is strict at once and nothing has to be listed anywhere.
import { spawnSync } from 'node:child_process';
import { resolve } from 'node:path';

const WEB = resolve(import.meta.dirname, '..');
// TypeScript 7. The package named `typescript` is the 6.0 API, which only the linter's parser reads.
const TSC = resolve(WEB, 'node_modules/@typescript/native/bin/tsc');

function tsc(...options) {
  const run = spawnSync(process.execPath, [TSC, '-p', 'tsconfig.json', '--pretty', 'false', ...options], {
    cwd: WEB, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024,
  });
  if (run.error || run.status === null) throw run.error || new Error(`tsc was stopped by ${run.signal}`);
  return { status: run.status, output: run.stdout + run.stderr };
}

const loose = tsc();
if (loose.status !== 0) {
  process.stdout.write(loose.output);
  process.exit(loose.status);
}

const strict = tsc('--strict');
// Each error starts a line; the lines that explain it are indented under it.
const errors = strict.output.split(/\n(?=\S)/).filter((error) => error.trim());
const inTypeScript = errors.filter((error) => /^[^(\n]+\.tsx?\(\d+,\d+\): error /.test(error));
// Anything that is not an error in a JavaScript file is unexpected, such as a bad option, and also fails.
const unknown = errors.filter((error) => !/^[^(\n]+\.([cm]?jsx?|tsx?)\(\d+,\d+\): error /.test(error));
const failures = [...unknown, ...inTypeScript];
if (failures.length || (strict.status !== 0 && !errors.length)) {
  process.stdout.write(`${failures.join('\n') || `tsc --strict failed with status ${strict.status}`}\n`);
  process.exit(1);
}
