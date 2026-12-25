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
import { confirmAction } from './ConfirmDialog.jsx';
import { isCheckedFile } from './fileProblems.js';

async function problemsIn(file: File): Promise<string[]> {
  if (!isCheckedFile(file.name)) return /\.zip$/i.test(file.name) ? ['DocketHall cannot check the files inside a ZIP file.'] : [];
  if (/\.(doc|xls|ppt)$/i.test(file.name)) return ['This is an old type of file, which cannot be checked.'];
  const fd = new FormData();
  fd.append('file', file);
  try {
    return (await api('/api/pdf/check', { method: 'POST', body: fd })).problems || [];
  } catch (err) {
    return [`It could not be checked. ${(err as Error).message}`];
  }
}

/** Show what is wrong with a file before it goes to a person. True when there is nothing, or staff send it anyway. */
export async function confirmFileToSend(file: File) {
  const problems = await problemsIn(file);
  if (!problems.length) return true;
  return confirmAction({
    title: 'Send a file that some people cannot read?',
    message: `${file.name}: ${problems.join(' ')}`,
    confirmLabel: 'Send Anyway',
    cancelLabel: 'Go Back',
  });
}
