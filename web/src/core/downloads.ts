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

import { refresh } from './loaded.js';
import { ApiError, apiFetch, formatApiError } from './http.js';
import type { ShowToast } from './toast.jsx';
import { clearClientSessionCaches } from './session.js';

/** Save the answer as a file. False when the session has ended and the page is going away. */
async function _saveResponse(res: Response, fallbackFilename: string, errorPrefix: string) {
  if (res.status === 401) {
    clearClientSessionCaches();
    location.replace('/');
    return false;
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new ApiError(formatApiError(err, `${errorPrefix} (${res.status})`), res.status);
  }
  const cd = res.headers.get('Content-Disposition') || '';
  const m = cd.match(/filename="?([^"]+)"?/i);
  const filename = m ? m[1] : fallbackFilename;
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  return true;
}

export async function downloadBackupArchive(showToast?: ShowToast) {
  const res = await apiFetch('/api/backup/export', { skipAuthRedirect: true });
  const downloaded = await _saveResponse(res, 'dockethall_backup.zip', 'Backup export failed');
  if (!downloaded) return;
  await refresh('/api/backup');
  if (showToast) showToast('Backup archive downloaded', 'ok');
}

export async function downloadOffsiteSnapshot(objectKey: string, showToast?: ShowToast) {
  const res = await apiFetch(`/api/backup/snapshots/download?key=${encodeURIComponent(objectKey)}`, {
    skipAuthRedirect: true,
  });
  const fallback = String(objectKey || '').split('/').pop() || 'dockethall_backup.zip';
  const downloaded = await _saveResponse(res, fallback, 'Snapshot download failed');
  if (!downloaded) return;
  if (showToast) showToast('Snapshot downloaded', 'ok');
}

/**
 * Download a spreadsheet that the server makes. What the server has to say about it, such as that rows are missing,
 * stays on the screen until it is dismissed.
 */
export async function downloadSpreadsheet(url: string, showToast: ShowToast) {
  try {
    const res = await apiFetch(url, { skipAuthRedirect: true });
    if (!(await _saveResponse(res, 'export.csv', 'The export failed'))) return;
    const note = res.headers.get('X-File-Note');
    showToast(note || 'Spreadsheet downloaded', note ? 'warning' : 'ok');
  } catch (err) {
    showToast((err as Error).message || 'The export failed', 'error');
  }
}
