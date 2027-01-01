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
import { refresh } from '../../../core/loaded.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { nameFailed, sendEach } from '../../../core/sendEach.js';
import { counted } from '../../../core/words.js';
import { useToast } from '../../../core/toast.jsx';
import type { ApplyCase } from './useCaseSelection.js';
import type { Complaint, ComplaintDocument } from '../types.js';
import type { StaffComplaintOut } from '../../../core/apiTypes/index.js';

/** Upload, publish and delete attachments on the open case. */
export function useDocumentActions(selected: Complaint, applyCase: ApplyCase) {
  const showToast = useToast();
  const [uploading, setUploading] = useState(false);

  async function handleUploadDoc(fileList: FileList | null, { category, confidential }: { category: string; confidential: boolean }) {
    const files = Array.from(fileList || []); // the box is emptied while they are sent
    if (uploading || !files.length) return;
    setUploading(true);
    try {
      const failed = await sendEach(files, async (f) => {
        const fd = new FormData();
        fd.append('file', f);
        fd.append('doc_category', category);
        fd.append('is_confidential', String(confidential));
        fd.append('title', f.name);
        applyCase(await api<StaffComplaintOut>(`/api/complaints/${selected.id}/documents`, {
          method: 'POST',
          body: fd,
        }));
      });
      const sent = files.length - failed.length;
      if (sent) showToast(`${counted(sent, 'document')} uploaded`, 'ok');
      if (failed.length) showToast(`Not uploaded: ${nameFailed(failed)}`, 'error');
      if (sent) await refresh('/api/complaints');
    } finally {
      setUploading(false);
    }
  }

  async function handleDocVisibility(d: ComplaintDocument, confidential: boolean) {
    const restore = holdFocus();
    applyCase(await api<StaffComplaintOut>(`/api/complaints/${selected.id}/documents/${d.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ is_confidential: confidential }),
    }));
    showToast(confidential ? 'Document is now confidential' : 'Document is now public', 'ok');
    await refresh('/api/complaints');
    restore();
  }

  async function handleDeleteDoc(d: ComplaintDocument) {
    const restore = holdFocus();
    applyCase(await api<StaffComplaintOut>(`/api/complaints/${selected.id}/documents/${d.id}`, { method: 'DELETE' }));
    showToast('Document deleted', 'ok');
    await refresh('/api/complaints');
    restore();
  }

  return { uploading, handleUploadDoc, handleDocVisibility, handleDeleteDoc };
}
