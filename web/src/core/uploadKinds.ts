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

// What a file box takes and how large a file may be, by the names of api/app/storage/file_types.py. They come with
// `/api/branding`, because an administrator can change some of the sizes on the server.
import { useSyncExternalStore } from 'react';
import { useToast } from './toast.jsx';

export interface UploadKind {
  accept: string;
  /** "PDF, PNG or JPG" */
  types: string;
  /** "8 MB or smaller" */
  size: string;
  max_bytes: number;
  too_large: string;
}

export type UploadKinds = Record<string, UploadKind>;

let kinds: UploadKinds = {};
const boxes = new Set<() => void>();

/** Use the kinds that the server sent. */
export function setUploadKinds(sent: UploadKinds | undefined) {
  if (!sent) return;
  kinds = sent;
  boxes.forEach((redraw) => redraw());
}

const watch = (redraw: () => void) => {
  boxes.add(redraw);
  return () => { boxes.delete(redraw); };
};

/** One kind. Undefined until the server has answered; it then refuses by itself what it does not take. */
export function useUploadKind(name: string): UploadKind | undefined {
  return useSyncExternalStore(watch, () => kinds[name]);
}

/** Why these files cannot be sent, or nothing. */
export function tooLarge(name: string, files: Iterable<File> | null | undefined): string {
  const kind = kinds[name];
  const large = kind ? Array.from(files || []).filter((file) => file.size > kind.max_bytes) : [];
  return large.length ? `${large.map((file) => file.name).join(', ')}: ${kind!.too_large}` : '';
}

/** For files dropped on a page: gives them back, or says that one is too large and gives none. A FileInput asks by itself. */
export function useSizeCheck(name: string): (files: Iterable<File> | null | undefined) => File[] {
  const showToast = useToast();
  return (files) => {
    const problem = tooLarge(name, files);
    if (problem) showToast(problem, 'error');
    return problem ? [] : Array.from(files || []);
  };
}
