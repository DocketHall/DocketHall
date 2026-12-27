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

interface SizeLimit {
  max_bytes: number;
  too_large: string;
}

export interface UploadKind extends SizeLimit {
  accept: string;
  /** "PDF, PNG or JPG" */
  types: string;
  /** "8 MB or smaller" */
  size: string;
  /** Files of these endings have a lower limit than the others. */
  smaller?: (SizeLimit & { accept: string }) | null;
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

/** The files that may be sent, and why the others may not. */
export function sortBySize(name: string, files: Iterable<File> | null | undefined): { fit: File[]; problem: string } {
  const kind = kinds[name];
  const fit: File[] = [];
  const refused = new Map<string, string[]>();
  for (const file of files || []) {
    const { smaller } = kind || {};
    const lower = smaller?.accept.split(',').some((ending) => file.name.toLowerCase().endsWith(ending));
    const limit = lower ? smaller : kind;
    if (!limit || file.size <= limit.max_bytes) fit.push(file);
    else refused.set(limit.too_large, [...(refused.get(limit.too_large) || []), file.name]);
  }
  return { fit, problem: Array.from(refused, ([reason, names]) => `${names.join(', ')}: ${reason}`).join('. ') };
}

/** For files dropped on a page: gives back those that may be sent, and names the others. A FileInput asks by itself. */
export function useSizeCheck(name: string): (files: Iterable<File> | null | undefined) => File[] {
  const showToast = useToast();
  return (files) => {
    const { fit, problem } = sortBySize(name, files);
    if (problem) showToast(problem, 'error');
    return fit;
  };
}
