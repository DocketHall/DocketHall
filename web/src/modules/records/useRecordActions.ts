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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { editedFields } from '../../core/recordForm.js';
import { warnPdf } from '../../core/warnPdf.js';
import { PUBLISH_WITHOUT_FILE, renewalDays } from './recordFields.js';
import type { FormEvent } from 'react';
import type { useToast } from '../../core/toast.jsx';
import type { useSelectedRecord } from './useSelectedRecord.js';
import type { RepositoryRecord, Thrown } from './types.js';

/** Saving, deleting and file changes for the open record. */
export function useRecordActions({ record, loadRecords, closeDetail, uploadFile, showToast }: {
  record: ReturnType<typeof useSelectedRecord>;
  loadRecords: () => unknown;
  closeDetail: () => void;
  uploadFile: (url: string, file: File, fields: Record<string, string>) => Promise<RepositoryRecord>;
  showToast: ReturnType<typeof useToast>;
}) {
  const { selected, edit, setEditError, selectedIdRef, applyRecord } = record;
  const [savingEdit, setSavingEdit] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);

  async function handleSaveEdit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setEditError(null);
    if (!selected || !edit) return;
    const changes = editedFields(edit.base, edit.form);
    if (!Object.keys(changes).length) {
      showToast('No changes to save', 'ok');
      return;
    }
    if (changes.is_public && !selected.files?.length && !(await confirmAction(PUBLISH_WITHOUT_FILE))) return;
    setSavingEdit(true);
    try {
      const updated = await api<RepositoryRecord>(`/api/records/${selected.id}`, {
        method: 'PATCH',
        body: JSON.stringify(
          'renewal_notice_days' in changes
            ? { ...changes, renewal_notice_days: renewalDays(changes.renewal_notice_days) }
            : changes,
        ),
      });
      showToast('Record updated', 'ok');
      applyRecord(updated, changes);
      await loadRecords();
    } catch (err) {
      setEditError(err);
    } finally {
      setSavingEdit(false);
    }
  }

  async function handleDeleteRecord(rec: RepositoryRecord) {
    if (!(await confirmAction(`Delete "${rec.title}" and all attached files?`))) return;
    try {
      await api(`/api/records/${rec.id}`, { method: 'DELETE' });
      showToast('Record deleted', 'ok');
      if (selectedIdRef.current === rec.id) closeDetail();
      await loadRecords();
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to delete record', 'error');
    }
  }

  async function uploadFiles(fileList: FileList | File[] | null) {
    if (!selected || !fileList || fileList.length === 0) return;
    setUploading(true);
    try {
      for (const file of Array.from(fileList)) {
        await warnPdf(file, showToast);
        applyRecord(await uploadFile(`/api/records/${selected.id}/files`, file, { title: file.name }));
      }
      showToast('File(s) uploaded', 'ok');
      await loadRecords();
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to upload file', 'error');
    } finally {
      setUploading(false);
    }
  }

  async function handleDeleteFile(fileId: number) {
    if (!selected) return;
    if (!(await confirmAction('Remove this attached file?'))) return;
    try {
      const updated = await api<RepositoryRecord>(`/api/records/${selected.id}/files/${fileId}`, {
        method: 'DELETE',
      });
      applyRecord(updated);
      showToast('File removed', 'ok');
      await loadRecords();
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to remove file', 'error');
    }
  }

  return {
    savingEdit, uploading, dragOver, setDragOver,
    handleSaveEdit, handleDeleteRecord, uploadFiles, handleDeleteFile,
  };
}
