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

import { fireEvent } from '@testing-library/react';
import { setUploadKinds } from '../core/uploadKinds.js';

const MB = 1024 * 1024;

/** What the server says of one kind of file, as after `/api/branding`. */
export function serveUploadKind(name, { accept = '.pdf,.png', types = 'PDF or PNG', megabytes = 8, smaller = null } = {}) {
  const size = `${megabytes} MB or smaller`;
  setUploadKinds({ [name]: { accept, types, size, max_bytes: megabytes * MB, too_large: `The file must be ${size}`, wrong_type: `Send a ${types} file`, smaller } });
}

/** A file that says it has this many megabytes, and `extra` bytes. */
export function fileOf(name, megabytes, extra = 0) {
  const file = new File(['x'], name);
  Object.defineProperty(file, 'size', { value: megabytes * MB + extra });
  return file;
}

/** The part of a browser's DataTransfer that puts files in a box, which jsdom does not have. */
class Files {
  files = [];

  items = { add: (file) => this.files.push(file) };
}

/** Choose these files. As in a browser, the box is empty once its value is cleared, and a page may put other files in it. */
export function pick(box, ...files) {
  globalThis.DataTransfer ??= Files;
  let chosen = files;
  Object.defineProperty(box, 'files', { configurable: true, get: () => chosen, set: (others) => { chosen = others; } });
  Object.defineProperty(box, 'value', { configurable: true, get: () => '', set: () => { chosen = []; } });
  fireEvent.change(box);
}
