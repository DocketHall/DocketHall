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
import { pagesOfFiles } from './siteExport.js';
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
/** A PDF with an empty box, whose first page may say what its name does not. */
export const canLookInside = (f: PastFile) => isWaiting(f) && !isReady(f) && f.file.name.toLowerCase().endsWith('.pdf');

const sameFile = (a: File, b: File) => a.name === b.name && a.size === b.size && a.lastModified === b.lastModified
  && a.webkitRelativePath === b.webkitRelativePath;

/** The name of a file after its folders, or after the page of the old website that linked it. Both can say the board, the kind or the year. */
const nameInPlace = (file: File, pages: Map<string, string>) => {
  const page = pages.get(file.name);
  return (page ? `${page}/${file.name}` : file.webkitRelativePath || file.name).slice(-500);
};

/** What a document or a page says, in the boxes that are still empty. */
const filledIn = (f: PastFile, guess: PastFileGuessOut): PastFile => ({
  ...f,
  meeting_date: f.meeting_date || guess.meeting_date,
  body: f.body || guess.body,
  file_kind: f.file_kind || (guess.file_kind ?? ''),
  special: f.special || guess.special,
  notes: [...new Set([...f.notes, ...guess.notes])],
  refused: '',
});

async function guessesFor(files: File[], pages: Map<string, string>): Promise<PastFileGuessOut[]> {
  const found: PastFileGuessOut[] = [];
  for (let at = 0; at < files.length; at += NAMES_AT_ONCE) {
    const names = files.slice(at, at + NAMES_AT_ONCE).map((f) => nameInPlace(f, pages));
    found.push(...(await api<PastFileGuessesOut>('/api/agendas/past-meetings/read-names', { method: 'POST', body: JSON.stringify({ names }) })).files);
  }
  return found;
}

/** The files that a person picked, with what their names suggest, until each has reached the agenda of its meeting. */
export function usePastFiles() {
  const [files, setFiles] = useState<PastFile[]>([]);
  const [progress, setProgress] = useState<{ done: number; of: number } | null>(null);
  const [looking, setLooking] = useState<{ done: number; of: number } | null>(null);
  const nextId = useRef(1);
  const pages = useRef(new Map<string, string>());

  const change = (id: number, changes: Partial<PastFile>) => setFiles((all) => all.map((f) => (f.id === id ? { ...f, ...changes } : f)));

  const add = async (picked: File[]) => {
    const fresh = picked.filter((file) => !files.some((f) => sameFile(f.file, file)));
    const guesses = await guessesFor(fresh, pages.current);
    const rows = guesses.map(({ meeting_date, body, file_kind, special, notes, problem }, n): PastFile => ({
      id: nextId.current + n, file: fresh[n], meeting_date, body, file_kind: file_kind ?? '', special, notes, problem, refused: '', imported: null,
    }));
    nextId.current += rows.length;
    setFiles((all) => [...all, ...rows]);
  };

  /** Learn from the export of an old website which page linked each file, also for the files that are listed already. */
  const readExport = async (xml: File) => {
    pages.current = pagesOfFiles(await xml.text());
    const unclear = files.filter((f) => isWaiting(f) && !isReady(f) && pages.current.has(f.file.name));
    const guesses = await guessesFor(unclear.map((f) => f.file), pages.current);
    const guessOf = new Map(unclear.map((f, n) => [f.id, guesses[n]]));
    setFiles((all) => all.map((f) => { const guess = guessOf.get(f.id); return guess ? filledIn(f, guess) : f; }));
    return pages.current.size;
  };

  /** Read the start of each PDF with an empty box. What a person or the name has said stays. */
  const lookInside = async () => {
    const unclear = files.filter(canLookInside);
    for (const [n, { id, file }] of unclear.entries()) {
      setLooking({ done: n, of: unclear.length });
      try {
        const said = await uploadFile<PastFileGuessOut>('/api/agendas/past-meetings/read-heading', file);
        setFiles((all) => all.map((f) => (f.id === id ? filledIn(f, said) : f)));
      } catch (err) {
        change(id, { refused: (err as Error).message }); // what a failed request throws is an Error
      }
    }
    setLooking(null);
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

  return { files, progress, looking, add, change, readExport, lookInside, fillEmpty, importReady, remove: (id: number) => setFiles((all) => all.filter((f) => f.id !== id)) };
}
