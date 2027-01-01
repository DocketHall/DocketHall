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
import { useToast } from '../../../core/toast.jsx';
import { nameFailed, sendEach } from '../../../core/sendEach.js';
import { uploadFile } from '../../../core/uploadFile.js';
import { warnUploadCheck } from '../../../core/warnPdf.js';
import type { Agenda, AgendaItem, UpdateAgenda, UploadCheck } from '../types.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

interface UploadTarget {
  agenda: Agenda;
  item: AgendaItem;
  onAgendaUpdated: UpdateAgenda;
}

/** Attaches files to an item, for the form and for files dropped on the item. Throws what says which were refused. */
export default function useItemUpload({ agenda, item, onAgendaUpdated }: UploadTarget) {
  const [uploading, setUploading] = useState(false);
  const showToast = useToast();

  const upload = async (files: File[], fields: Record<string, string> = {}) => {
    setUploading(true);
    let latest: Agenda | null = null;
    const checks: [UploadCheck | null | undefined, File][] = [];
    const failed = await sendEach(files, async (f) => {
      const { upload_check: check, ...updated } = await uploadFile<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${item.id}/documents`, f, fields);
      latest = updated;
      checks.push([check, f]);
    });
    if (latest) onAgendaUpdated(latest);
    setUploading(false);
    for (const [check, f] of checks) warnUploadCheck(check, f, showToast);
    if (failed.length) throw new Error(`${checks.length ? `Uploaded ${checks.length} of ${files.length} files. ` : ''}Not uploaded: ${nameFailed(failed)}`);
  };

  return { uploading, upload };
}
