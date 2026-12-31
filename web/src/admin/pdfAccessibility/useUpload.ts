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

import { useEffect, useRef, useState } from 'react';
import type React from 'react';
import { api } from '../../core/api.js';
import { validationError } from '../../core/http.js';
import type { HtmlPreview, UploadCheck, UploadRemediation } from './types.js';
import type { ShowToast } from '../../core/toast.jsx';
import { counted } from '../../core/words.js';
import type { ConvertedDocumentOut, PdfUploadCheckOut, UploadRemediationOut } from '../../core/apiTypes/index.js';

const noFile = () => validationError([{ loc: ['body', 'file'], msg: 'Select a PDF file first.' }]);

/** The file chosen on this computer and what has come of it. Held by the page so tabs keep it. */
export function useUploadState() {
  const [uploadBlobUrl, setUploadBlobUrl] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);
  const [uploadTitle, setUploadTitle] = useState('');
  const [uploadLang, setUploadLang] = useState('');
  const [uploadOcr, setUploadOcr] = useState(true);
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadCheck, setUploadCheck] = useState<UploadCheck | null>(null);
  const [uploadChecking, setUploadChecking] = useState(false);
  const [uploadResult, setUploadResult] = useState<UploadRemediation | null>(null);
  const [uploadError, setUploadError] = useState<unknown>(null);

  useEffect(() => () => {
    if (uploadBlobUrl) URL.revokeObjectURL(uploadBlobUrl);
  }, [uploadBlobUrl]);

  return {
    uploadBlobUrl, setUploadBlobUrl, fileRef, uploadTitle, setUploadTitle, uploadLang, setUploadLang, uploadOcr, setUploadOcr,
    uploadBusy, setUploadBusy, uploadCheck, setUploadCheck, uploadChecking, setUploadChecking, uploadResult, setUploadResult,
    uploadError, setUploadError,
  };
}

/** What a conversion changes in the preview dialog. */
interface PreviewSetters {
  setPreviewTarget: (target: null) => void;
  setCompanion: (companion: null) => void;
  setSplitView: (split: boolean) => void;
  setHtmlPreview: (preview: HtmlPreview) => void;
}

export function useUploadActions(upload: ReturnType<typeof useUploadState>, { preview, showToast }: { preview: PreviewSetters; showToast: ShowToast }) {
  const {
    uploadBlobUrl, setUploadBlobUrl, fileRef, uploadTitle, uploadLang, uploadOcr, setUploadBusy, setUploadCheck,
    setUploadChecking, uploadResult, setUploadResult, setUploadError,
  } = upload;
  const { setPreviewTarget, setCompanion, setSplitView, setHtmlPreview } = preview;

  async function handleFileSelected(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (uploadBlobUrl) URL.revokeObjectURL(uploadBlobUrl);
    setUploadCheck(null);
    setUploadResult(null);
    setUploadError(null);
    if (!f) {
      setUploadChecking(false);
      setUploadBlobUrl('');
      return;
    }
    setUploadBlobUrl(URL.createObjectURL(f));
    setUploadChecking(true);
    const stillChosen = () => fileRef.current?.files?.[0] === f;
    try {
      const fd = new FormData();
      fd.append('file', f);
      const check = await api<PdfUploadCheckOut>('/api/pdf/check', { method: 'POST', body: fd });
      if (stillChosen()) setUploadCheck(check);
    } catch (err) {
      if (stillChosen()) setUploadError(err);
    } finally {
      if (stillChosen()) setUploadChecking(false);
    }
  }

  async function handleUploadRemediate(e?: React.SyntheticEvent) {
    if (e?.preventDefault) e.preventDefault();
    const f = fileRef.current?.files?.[0];
    if (!f) {
      setUploadError(noFile());
      return;
    }
    setUploadBusy(true);
    setUploadResult(null);
    setUploadError(null);
    try {
      const fd = new FormData();
      fd.append('file', f);
      fd.append('title', uploadTitle.trim());
      fd.append('language', uploadLang.trim());
      fd.append('run_ocr', uploadOcr ? 'true' : 'false');
      const res = await api<UploadRemediationOut>('/api/pdf/remediate', { method: 'POST', body: fd });
      setUploadResult(res);
      const left = res.remaining_problems?.length || 0;
      const outcome = res.changed ? 'The updated file is ready.' : 'Nothing in this file was changed.';
      showToast(left ? `${outcome} ${counted(left, 'problem remains', 'problems remain')}.` : `${outcome} It still needs human review.`, left ? 'warning' : 'ok');
    } catch (err) {
      setUploadError(err);
    } finally {
      setUploadBusy(false);
    }
  }

  async function handleUploadHtml(e?: React.SyntheticEvent) {
    if (e?.preventDefault) e.preventDefault();
    const f = fileRef.current?.files?.[0];
    if (!f) {
      setUploadError(noFile());
      return;
    }
    setUploadBusy(true);
    setUploadError(null);
    try {
      const fd = new FormData();
      fd.append('file', f);
      fd.append('title', uploadTitle.trim());
      const res = await api<ConvertedDocumentOut>('/api/pdf/accessible-html', { method: 'POST', body: fd });
      setPreviewTarget(null);
      setCompanion(null);
      setSplitView(Boolean(uploadBlobUrl));
      setHtmlPreview(res);
    } catch (err) {
      setUploadError(err);
    } finally {
      setUploadBusy(false);
    }
  }

  function downloadRemediated() {
    if (!uploadResult?.pdf_base64) return;
    const bin = atob(uploadResult.pdf_base64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
    const blob = new Blob([bytes], { type: 'application/pdf' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = uploadResult.filename || 'remediated.pdf';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  return { handleFileSelected, handleUploadRemediate, handleUploadHtml, downloadRemediated };
}
