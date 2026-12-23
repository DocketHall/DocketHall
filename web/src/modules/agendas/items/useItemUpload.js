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
import { api } from '../../../core/api.js';
import { checkPdfFileBeforeUpload } from '../../../core/a11y.js';
import { useToast } from '../../../core/toast.jsx';
import { IMAGE_DOC_RE } from './ImageDescription.jsx';

/** The attachment form's fields and the upload they (or a file drop) start. */
export default function useItemUpload({ agenda, item, onAgendaUpdated }) {
  const [docTitle, setDocTitle] = useState('');
  const [docErr, setDocErr] = useState('');
  const [docAlt, setDocAlt] = useState('');
  const [pickedImage, setPickedImage] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef(null);
  const showToast = useToast();

  const handleUploadFiles = async (files, explicitTitle = '', altText = '') => {
    if (uploading) return;
    setDocErr('');
    setUploading(true);
    let latest = null;
    const uploaded = [];
    const failed = [];
    for (const f of files) {
      const fd = new FormData();
      fd.append('file', f);
      if (files.length === 1 && explicitTitle) fd.append('title', explicitTitle);
      if (altText && IMAGE_DOC_RE.test(f.name)) fd.append('alt_text', altText);
      try {
        latest = await api(`/api/agendas/${agenda.id}/items/${item.id}/documents`, { method: 'POST', body: fd });
        uploaded.push(f);
      } catch (err) {
        failed.push(`"${f.name}": ${err.message}`);
      }
    }
    if (latest) onAgendaUpdated(latest);
    if (failed.length) {
      setDocErr(`${uploaded.length ? `Uploaded ${uploaded.length} of ${files.length} files. ` : ''}Not uploaded: ${failed.join('; ')}`);
    } else {
      setDocTitle('');
      setDocAlt('');
      setPickedImage(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
    setUploading(false);
    for (const f of uploaded) {
      const res = await checkPdfFileBeforeUpload(f).catch(() => null);
      if (res && !res.compliant) {
        const textFail = (res.checks || []).some((c) => c.id === 'text' && c.status === 'fail');
        showToast(
          textFail
            ? `Accessibility warning: "${f.name}" has no selectable text layer (scanned PDF).`
            : `Accessibility warning: "${f.name}" scored ${res.score}% (${res.summary}). Use Check PDF for details.`,
          'error',
        );
      }
    }
  };

  return {
    docTitle, setDocTitle, docErr, docAlt, setDocAlt, pickedImage, setPickedImage,
    uploading, fileInputRef, handleUploadFiles,
  };
}
