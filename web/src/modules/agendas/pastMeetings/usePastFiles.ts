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

import { useRef, useState } from 'react';
import { api } from '../../../core/api.js';
import { uploadFile } from '../../../core/uploadFile.js';
import { sendEach } from '../../../core/sendEach.js';
import type { PastFileGuessesOut, PastFileGuessOut, PastFileImportedOut } from '../../../core/apiTypes/index.js';

/** What a person can correct. Empty where nobody has said it yet. */
export interface PastFileChoice {
  meeting_date: string;
  body: string;
  file_kind: '' | NonNullable<PastFileGuessOut['file_kind']>;
  special: boolean;
}

export interface PastFile extends PastFileChoice {
  id: number;
  file: File;
  notes: string[];
  /** Why this file can never be imported. */
  problem: string;
  /** Why the server did not take it the last time. */
  refused: string;
  imported: PastFileImportedOut | null;
}

// How many names the server reads at once.
const NAMES_AT_ONCE = 200;

export const isReady = (f: PastFile) => !f.problem && !f.imported && Boolean(f.meeting_date && f.body && f.file_kind);
export const isWaiting = (f: PastFile) => !f.problem && !f.imported;

const sameFile = (a: File, b: File) => a.name === b.name && a.size === b.size && a.lastModified === b.lastModified
  && a.webkitRelativePath === b.webkitRelativePath;

async function guessesFor(files: File[]): Promise<PastFileGuessOut[]> {
  const found: PastFileGuessOut[] = [];
  for (let at = 0; at < files.length; at += NAMES_AT_ONCE) {
    const names = files.slice(at, at + NAMES_AT_ONCE).map((f) => f.name);
    found.push(...(await api<PastFileGuessesOut>('/api/agendas/past-meetings/read-names', { method: 'POST', body: JSON.stringify({ names }) })).files);
  }
  return found;
}

/** The files that a person picked, with what their names suggest, until each has reached the agenda of its meeting. */
export function usePastFiles() {
  const [files, setFiles] = useState<PastFile[]>([]);
  const [progress, setProgress] = useState<{ done: number; of: number } | null>(null);
  const nextId = useRef(1);

  const change = (id: number, changes: Partial<PastFile>) => setFiles((all) => all.map((f) => (f.id === id ? { ...f, ...changes } : f)));

  const add = async (picked: File[]) => {
    const fresh = picked.filter((file) => !files.some((f) => sameFile(f.file, file)));
    const guesses = await guessesFor(fresh);
    const rows = guesses.map(({ meeting_date, body, file_kind, special, notes, problem }, n): PastFile => ({
      id: nextId.current + n, file: fresh[n], meeting_date, body, file_kind: file_kind ?? '', special, notes, problem, refused: '', imported: null,
    }));
    nextId.current += rows.length;
    setFiles((all) => [...all, ...rows]);
  };

  /** Give a board or a kind to the files that have none. */
  const fillEmpty = (key: 'body' | 'file_kind', value: string) => setFiles((all) => all.map((f) => (
    isWaiting(f) && !f[key] ? { ...f, [key]: value } : f
  )));

  const importReady = async (reason: string) => {
    const ready = files.filter(isReady);
    const rowOf = new Map(ready.map((f) => [f.file, f]));
    let done = 0;
    setProgress({ done, of: ready.length });
    const failed = await sendEach(rowOf.keys(), async (file) => {
      const row = rowOf.get(file);
      if (!row) return;
      try {
        const imported = await uploadFile<PastFileImportedOut>('/api/agendas/past-meetings/files', file, {
          meeting_date: row.meeting_date, body: row.body, file_kind: row.file_kind, special: String(row.special), reason,
        });
        change(row.id, { imported, refused: '', notes: imported.notes });
      } finally {
        done += 1;
        setProgress({ done, of: ready.length });
      }
    });
    for (const { file, message } of failed) {
      const row = rowOf.get(file);
      if (row) change(row.id, { refused: message });
    }
    setProgress(null);
    return { sent: ready.length - failed.length, failed: failed.length };
  };

  return { files, progress, add, change, fillEmpty, importReady, remove: (id: number) => setFiles((all) => all.filter((f) => f.id !== id)) };
}
