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

import { useState } from 'react';
import { api } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import { nameFailed, sendEach } from '../../core/sendEach.js';
import { counted } from '../../core/words.js';
import { warnPdf } from '../../core/warnPdf.js';
import type { useToast } from '../../core/toast.jsx';
import type { RepositoryRecord, Thrown } from './types.js';
import type { StaffRecordOut } from '../../core/apiTypes/index.js';
import { uploadFile } from '../../core/uploadFile.js';

/** Deleting the open record, and changing its files. */
export function useRecordActions({ selected, applyRecord, isOpen, closeDetail, showToast }: {
  selected: RepositoryRecord | null;
  applyRecord: (updated: RepositoryRecord) => void;
  isOpen: (id: number) => boolean;
  closeDetail: () => void;
  showToast: ReturnType<typeof useToast>;
}) {
  const [uploading, setUploading] = useState(false);

  async function deleteRecord(rec: RepositoryRecord) {
    try {
      await api(`/api/records/${rec.id}`, { method: 'DELETE' });
      showToast('Record deleted', 'ok');
      if (isOpen(rec.id)) closeDetail();
      await refresh('/api/records');
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to delete record', 'error');
    }
  }

  async function uploadFiles(fileList: FileList | File[] | null) {
    const files = Array.from(fileList || []);
    if (!selected || !files.length) return;
    setUploading(true);
    try {
      const failed = await sendEach(files, async (file) => {
        await warnPdf(file, showToast);
        applyRecord(await uploadFile<StaffRecordOut>(`/api/records/${selected.id}/files`, file, { title: file.name }));
      });
      const sent = files.length - failed.length;
      if (sent) showToast(`${counted(sent, 'file')} uploaded`, 'ok');
      if (failed.length) showToast(`Not uploaded: ${nameFailed(failed)}`, 'error');
      if (sent) await refresh('/api/records');
    } finally {
      setUploading(false);
    }
  }

  async function deleteFile(fileId: number) {
    if (!selected) return;
    try {
      const updated = await api<StaffRecordOut>(`/api/records/${selected.id}/files/${fileId}`, {
        method: 'DELETE',
      });
      applyRecord(updated);
      showToast('File removed', 'ok');
      await refresh('/api/records');
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to remove file', 'error');
    }
  }

  return { uploading, deleteRecord, uploadFiles, deleteFile };
}
