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
import { api } from '../../../core/api.js';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import { fileProblems, isCheckedFile } from '../../../core/fileProblems.js';
import type { useToast } from '../../../core/toast.jsx';
import type { useCaseDrafts } from './useCaseDrafts.js';
import type { useCaseSelection } from './useCaseSelection.js';
import type { Complaint, ComplaintDocument, Thrown } from '../types.js';

/** Upload, publish and delete attachments on the open case. */
export function useDocumentActions({ selection, drafts, loadAll, showToast }: {
  selection: ReturnType<typeof useCaseSelection>;
  drafts: ReturnType<typeof useCaseDrafts>;
  loadAll: () => unknown;
  showToast: ReturnType<typeof useToast>;
}) {
  const { selected, applyCase } = selection;
  const { docCategory, docConfidential } = drafts;
  const [uploading, setUploading] = useState(false);

  async function handleUploadDoc(fileList: FileList | null) {
    if (!selected || uploading || !fileList || fileList.length === 0) return;
    setUploading(true);
    try {
      for (const f of Array.from(fileList)) {
        const fd = new FormData();
        fd.append('file', f);
        fd.append('doc_category', docCategory);
        fd.append('is_confidential', String(docConfidential));
        fd.append('title', f.name);
        applyCase(await api<Complaint>(`/api/complaints/${selected.id}/documents`, {
          method: 'POST',
          body: fd,
        }));
      }
      showToast('Document uploaded', 'ok');
      await loadAll();
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to upload document', 'error');
    } finally {
      setUploading(false);
    }
  }

  async function handleDocVisibility(d: ComplaintDocument, confidential: boolean) {
    const restore = holdFocus();
    // Staff are warned about a file that is hard to read, and may still publish it.
    const problems = !confidential && isCheckedFile(d.filename)
      ? await fileProblems(`/api/complaints/documents/${d.id}/accessibility`, d.filename).catch(() => ['It could not be checked for accessibility.'])
      : [];
    const warning = problems.length ? ` Accessibility warning: ${problems.join(' ')}` : '';
    if (!confidential && !(await confirmAction({
      message: `Show ${d.filename} in the public Complaint Log Book? Anyone will be able to download it. Check first that it does not identify the complainant.${warning}`,
      confirmLabel: 'Make Public',
      danger: true,
    }))) return;
    applyCase(await api<Complaint>(`/api/complaints/${selected!.id}/documents/${d.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ is_confidential: confidential }),
    }));
    showToast(confidential ? 'Document is now confidential' : 'Document is now public', 'ok');
    await loadAll();
    restore();
  }

  async function handleDeleteDoc(d: ComplaintDocument) {
    const restore = holdFocus();
    if (!(await confirmAction({ message: `Delete ${d.filename}? The file cannot be recovered.`, confirmLabel: 'Delete', danger: true }))) return;
    applyCase(await api<Complaint>(`/api/complaints/${selected!.id}/documents/${d.id}`, { method: 'DELETE' }));
    showToast('Document deleted', 'ok');
    await loadAll();
    restore();
  }

  return { uploading, handleUploadDoc, handleDocVisibility, handleDeleteDoc };
}
