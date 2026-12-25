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

import type { UploadCheck } from '../types.js';

interface FailedFile {
  file: File;
  message: string;
}

export async function uploadFiles(
  uploadFile: (url: string, file: File) => Promise<{ upload_check?: UploadCheck | null } | null | undefined>,
  subId: number,
  files: File[],
  onStored: (check: UploadCheck | null | undefined, file: File) => void,
) {
  const failed: FailedFile[] = [];
  for (const file of files) {
    try {
      const stored = await uploadFile(`/api/agendas/council/submissions/${subId}/documents`, file);
      onStored(stored?.upload_check, file);
    } catch (err) {
      // What a failed request or upload throws is an Error.
      failed.push({ file, message: (err as Error).message });
    }
  }
  return failed;
}

export const describeFailures = (failed: FailedFile[]) => failed.map((f) => `"${f.file.name}" (${f.message})`).join(', ');
