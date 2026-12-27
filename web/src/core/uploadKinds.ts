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
  /** "Send a PDF, PNG or JPG file" */
  wrong_type: string;
  /** Endings that are not offered, but of which the server says what to send instead. */
  not_offered?: string;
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

/** The files that may be sent, and why the others may not. `pictures`: a camera's own type is left to the server. */
export function sortFiles(name: string, files: Iterable<File> | null | undefined, { pictures = false } = {}): { fit: File[]; problem: string } {
  const kind = kinds[name];
  const endsWith = (file: File, endings: string) => endings.split(',').some((ending) => file.name.toLowerCase().endsWith(ending));
  const fit: File[] = [];
  const refused = new Map<string, string[]>();
  const whyNot = (file: File) => {
    if (!file.size) return 'The file is empty';
    if (!kind) return '';
    if (!pictures && !endsWith(file, kind.accept) && !(kind.not_offered && endsWith(file, kind.not_offered))) return kind.wrong_type;
    const limit = kind.smaller && endsWith(file, kind.smaller.accept) ? kind.smaller : kind;
    return file.size <= limit.max_bytes ? '' : limit.too_large;
  };
  for (const file of files || []) {
    const reason = whyNot(file);
    if (reason) refused.set(reason, [...(refused.get(reason) || []), file.name]);
    else fit.push(file);
  }
  return { fit, problem: Array.from(refused, ([reason, names]) => `${names.join(', ')}: ${reason}`).join('. ') };
}

/** For files dropped on a page: gives back those that may be sent, and names the others. A FileInput asks by itself. */
export function useFileCheck(name: string): (files: Iterable<File> | null | undefined) => File[] {
  const showToast = useToast();
  return (files) => {
    const { fit, problem } = sortFiles(name, files);
    if (problem) showToast(problem, 'error');
    return fit;
  };
}
