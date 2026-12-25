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

import { useRef, useState } from 'react';
import { useToast } from '../../../core/toast.jsx';
import { usePdfUpload } from '../../../core/usePdfUpload.js';
import { warnUploadCheck } from '../../../core/warnPdf.js';
import { IMAGE_DOC_RE } from './ImageDescription.jsx';
import type { UserPayload } from '../../../core/types.js';
import type { Agenda, AgendaItem, UpdateAgenda, UploadCheck } from '../types.js';

interface UploadTarget {
  me: UserPayload | null;
  agenda: Agenda;
  item: AgendaItem;
  onAgendaUpdated: UpdateAgenda;
}

/** The attachment form's fields and the upload they (or a file drop) start. */
export default function useItemUpload({ me, agenda, item, onAgendaUpdated }: UploadTarget) {
  const [docTitle, setDocTitle] = useState('');
  const [docErr, setDocErr] = useState<Error | null>(null);
  const [docAlt, setDocAlt] = useState('');
  const [pickedImage, setPickedImage] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const showToast = useToast();
  const { uploadFile, overrideDialog } = usePdfUpload(me);

  const handleUploadFiles = async (files: File[], explicitTitle = '', altText = '') => {
    if (uploading) return;
    setDocErr(null);
    setUploading(true);
    let latest: Agenda | null = null;
    const uploaded: File[] = [];
    const checks: [UploadCheck | null | undefined, File][] = [];
    const failed: string[] = [];
    for (const f of files) {
      const fields: Record<string, string> = {};
      if (files.length === 1 && explicitTitle) fields.title = explicitTitle;
      if (altText && IMAGE_DOC_RE.test(f.name)) fields.alt_text = altText;
      try {
        const { upload_check: check, ...updated } = await uploadFile(`/api/agendas/${agenda.id}/items/${item.id}/documents`, f, fields);
        latest = updated;
        checks.push([check, f]);
        uploaded.push(f);
      } catch (err) {
        // What a failed request or upload throws is an Error.
        failed.push(`"${f.name}": ${(err as Error).message}`);
      }
    }
    if (latest) onAgendaUpdated(latest);
    if (failed.length) {
      setDocErr(new Error(`${uploaded.length ? `Uploaded ${uploaded.length} of ${files.length} files. ` : ''}Not uploaded: ${failed.join('; ')}`));
    } else {
      setDocTitle('');
      setDocAlt('');
      setPickedImage(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
    setUploading(false);
    for (const [check, f] of checks) warnUploadCheck(check, f, showToast);
  };

  return {
    docTitle, setDocTitle, docErr, docAlt, setDocAlt, pickedImage, setPickedImage,
    uploading, fileInputRef, handleUploadFiles, overrideDialog,
  };
}
