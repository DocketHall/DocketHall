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

import { api } from './api.js';
import type { FileProblemsOut } from './apiTypes/index.js';

// The files the server can check. It takes a few at a time, so they are asked about one after another.
const CHECKED = /\.(pdf|docx?|xlsx?|pptx?)$/i;
const answers = new Map<string, Promise<string[]>>();
let queue: Promise<unknown> = Promise.resolve();

/** Word, Excel and PowerPoint files, old types too. */
export const isOfficeFile = (name: string | null | undefined) => /\.(docx?|xlsx?|pptx?)$/i.test(name || '');

export const isCheckedFile = (name: string | null | undefined) => CHECKED.test(name || '');

/** What is wrong with a stored file, in plain words. A file does not change, so each is asked about once. */
export function fileProblems(url: string, name?: string): Promise<string[]> {
  const key = `${url} ${name}`;
  if (!answers.has(key)) {
    const answer = queue.then(() => api<FileProblemsOut>(url)).then((res) => res.problems);
    queue = answer.catch(() => {});
    answer.catch(() => answers.delete(key));
    answers.set(key, answer);
  }
  return answers.get(key)!;  // set above if it was not there
}
