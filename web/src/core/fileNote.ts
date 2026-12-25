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

import { formatSize } from './format.js';

const TYPES: Record<string, string> = {
  pdf: 'PDF', doc: 'Word', docx: 'Word', xls: 'Excel', xlsx: 'Excel', ppt: 'PowerPoint', pptx: 'PowerPoint',
  csv: 'CSV', txt: 'text', jpg: 'picture', jpeg: 'picture', png: 'picture', webp: 'picture', gif: 'picture',
};

/** What kind of file a name or an address says it is, or '' when it does not say. */
function fileType(name: string) {
  const path = String(name || '').split(/[?#]/)[0];
  return TYPES[path.slice(path.lastIndexOf('.') + 1).toLowerCase()] || '';
}

/**
 * The type and size of a file for the words of its link, such as "(PDF, 4.2 MB)", with only what is known.
 * @param name a file name or address
 */
export function fileNote(name: string, bytes: number | null = 0) {
  const parts = [fileType(name), bytes ? formatSize(bytes) : ''].filter(Boolean);
  return parts.length ? `(${parts.join(', ')})` : '';
}
