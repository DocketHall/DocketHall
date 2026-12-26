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

import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';

interface FileCheck {
  /** Why the upload will be refused, or "". */
  refused: string;
  problems: string[];
}

async function check(file: File): Promise<FileCheck> {
  const fd = new FormData();
  fd.append('file', file);
  try {
    return await api<FileCheck>('/api/records/requests/fulfillment-file/check', { method: 'POST', body: fd });
  } catch (err) {
    return { refused: '', problems: [`It could not be checked. ${(err as Error).message}`] };
  }
}

/**
 * Show what is wrong with a file before it goes to a person. True when there is nothing, or staff send it anyway.
 * Sending anyway is not offered for a file the server will not take: `onRefused` is told why.
 */
export async function confirmFileToSend(file: File, onRefused: (reason: string) => void) {
  const { refused, problems } = await check(file);
  if (refused) {
    onRefused(`${file.name} was not sent. ${refused}`);
    return false;
  }
  if (!problems.length) return true;
  return confirmAction({
    title: 'Send a file that some people cannot read?',
    message: `${file.name}: ${problems.join(' ')}`,
    confirmLabel: 'Send Anyway',
    cancelLabel: 'Go Back',
  });
}
