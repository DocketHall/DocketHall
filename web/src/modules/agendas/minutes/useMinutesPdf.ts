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
import { uploadFile } from '../../../core/uploadFile.js';
import { warnUploadCheck } from '../../../core/warnPdf.js';
import { useToast } from '../../../core/toast.jsx';
import type { Agenda } from '../types.js';
import type { MinutesUploadedOut } from '../../../core/apiTypes/index.js';

interface MinutesPdfOptions {
  agenda: Agenda;
  /** Shows what was done, or nothing. */
  say: (text: string) => void;
  fail: (error: unknown) => void;
}

/** Uploading a pre-made minutes PDF and going back to the generated one. */
export default function useMinutesPdf({ agenda, say, fail }: MinutesPdfOptions) {
  const [uploadingMinutes, setUploadingMinutes] = useState(false);
  const showToast = useToast();

  async function handleUploadMinutesPdf(file: File | null | undefined) {
    if (!file) return;
    setUploadingMinutes(true);
    say('');
    try {
      const { upload_check: check } = await uploadFile<MinutesUploadedOut>(`/api/agendas/${agenda.id}/minutes-pdf`, file);
      await refresh('/api/agendas');
      say(`Uploaded pre-made minutes PDF (${file.name}).`);
      warnUploadCheck(check, file, showToast);
    } catch (err) {
      fail(err);
    } finally {
      setUploadingMinutes(false);
    }
  }

  async function handleRevertMinutesPdf() {
    setUploadingMinutes(true);
    say('');
    try {
      await api(`/api/agendas/${agenda.id}/minutes-pdf`, { method: 'DELETE' });
      await refresh('/api/agendas');
      say('Reverted to generated minutes PDF.');
    } catch (err) {
      fail(err);
    } finally {
      setUploadingMinutes(false);
    }
  }

  return { uploadingMinutes, handleUploadMinutesPdf, handleRevertMinutesPdf };
}
