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
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api } from '../../../core/api.js';
import { announce } from '../../../core/announce.js';
import { usePdfUpload } from '../../../core/usePdfUpload.js';
import { warnUploadCheck } from '../../../core/warnPdf.js';
import { useToast } from '../../../core/toast.jsx';
import type { UserPayload } from '../../../core/types.js';
import type { Agenda, FormMessage, UpdateAgenda } from '../types.js';

interface MinutesPdfOptions {
  me: UserPayload | null;
  agenda: Agenda;
  onAgendaUpdated?: UpdateAgenda;
  onReload?: () => Promise<void>;
  setMsg: (msg: FormMessage) => void;
}

/** Uploading a pre-made minutes PDF and going back to the generated one. */
export default function useMinutesPdf({ me, agenda, onAgendaUpdated, onReload, setMsg }: MinutesPdfOptions) {
  const [uploadingMinutes, setUploadingMinutes] = useState(false);
  const showToast = useToast();
  const { uploadFile, overrideDialog } = usePdfUpload(me);

  async function handleUploadMinutesPdf(file: File | null | undefined) {
    if (!file) return;
    setUploadingMinutes(true);
    setMsg({ text: '', isError: false });
    try {
      const { upload_check: check, ...data } = await uploadFile(`/api/agendas/${agenda.id}/minutes-pdf`, file);
      if (onReload) {
        await onReload();
      } else {
        onAgendaUpdated?.({ ...agenda, ...data });
      }
      setMsg({ text: `Uploaded pre-made minutes PDF (${file.name}).`, isError: false });
      announce('Minutes PDF uploaded');
      warnUploadCheck(check, file, showToast);
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setMsg({ text: (err as Error).message || 'Upload failed', isError: true });
    } finally {
      setUploadingMinutes(false);
    }
  }

  async function handleRevertMinutesPdf() {
    if (!(await confirmAction('Remove the uploaded minutes PDF and revert to generated minutes?'))) return;
    setUploadingMinutes(true);
    setMsg({ text: '', isError: false });
    try {
      const data = await api(`/api/agendas/${agenda.id}/minutes-pdf`, { method: 'DELETE' });
      if (onReload) {
        await onReload();
      } else {
        onAgendaUpdated?.({ ...agenda, ...data });
      }
      setMsg({ text: 'Reverted to generated minutes PDF.', isError: false });
    } catch (err) {
      setMsg({ text: (err as Error).message || 'Revert failed', isError: true });
    } finally {
      setUploadingMinutes(false);
    }
  }

  return { uploadingMinutes, overrideDialog, handleUploadMinutesPdf, handleRevertMinutesPdf };
}
