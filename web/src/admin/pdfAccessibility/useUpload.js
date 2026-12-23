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
import { api } from '../../core/api.js';

/** The file chosen on this computer and what has come of it. Held by the page so tabs keep it. */
export function useUploadState() {
  const [uploadBlobUrl, setUploadBlobUrl] = useState('');
  const fileRef = useRef(null);
  const [uploadTitle, setUploadTitle] = useState('');
  const [uploadLang, setUploadLang] = useState('');
  const [uploadOcr, setUploadOcr] = useState(true);
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadCheck, setUploadCheck] = useState(null);
  const [uploadChecking, setUploadChecking] = useState(false);
  const [uploadResult, setUploadResult] = useState(null);
  const [uploadError, setUploadError] = useState(null);

  useEffect(() => () => {
    if (uploadBlobUrl) URL.revokeObjectURL(uploadBlobUrl);
  }, [uploadBlobUrl]);

  return {
    uploadBlobUrl, setUploadBlobUrl, fileRef, uploadTitle, setUploadTitle, uploadLang, setUploadLang, uploadOcr, setUploadOcr,
    uploadBusy, setUploadBusy, uploadCheck, setUploadCheck, uploadChecking, setUploadChecking, uploadResult, setUploadResult,
    uploadError, setUploadError,
  };
}

export function useUploadActions(upload, { preview, showToast }) {
  const {
    uploadBlobUrl, setUploadBlobUrl, fileRef, uploadTitle, uploadLang, uploadOcr, setUploadBusy, setUploadCheck,
    setUploadChecking, uploadResult, setUploadResult, setUploadError,
  } = upload;
  const { setPreviewTarget, setCompanion, setSplitView, setHtmlPreview } = preview;

  async function handleFileSelected(e) {
    const f = e.target.files?.[0];
    if (uploadBlobUrl) URL.revokeObjectURL(uploadBlobUrl);
    setUploadCheck(null);
    setUploadResult(null);
    if (!f) {
      setUploadBlobUrl('');
      return;
    }
    setUploadBlobUrl(URL.createObjectURL(f));
    setUploadChecking(true);
    try {
      const fd = new FormData();
      fd.append('file', f);
      const check = await api('/api/pdf/check', { method: 'POST', body: fd });
      setUploadCheck(check);
    } catch {
      setUploadCheck(null);
    } finally {
      setUploadChecking(false);
    }
  }

  async function handleUploadRemediate(e) {
    if (e?.preventDefault) e.preventDefault();
    const f = fileRef.current?.files?.[0];
    if (!f) {
      showToast('Select a PDF file first', 'error');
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
      const res = await api('/api/pdf/remediate', { method: 'POST', body: fd });
      setUploadResult(res);
      const left = res.remaining_problems?.length || 0;
      showToast(`Set title and language. ${left ? `${left} problem(s) remain.` : 'It still needs human review.'}`, 'info');
    } catch (err) {
      setUploadError(err);
      showToast(err.message || 'PDF remediation failed', 'error');
    } finally {
      setUploadBusy(false);
    }
  }

  async function handleUploadHtml(e) {
    if (e?.preventDefault) e.preventDefault();
    const f = fileRef.current?.files?.[0];
    if (!f) {
      showToast('Select a PDF file first', 'error');
      return;
    }
    setUploadBusy(true);
    setUploadError(null);
    try {
      const fd = new FormData();
      fd.append('file', f);
      fd.append('title', uploadTitle.trim());
      const res = await api('/api/pdf/accessible-html', { method: 'POST', body: fd });
      setPreviewTarget(null);
      setCompanion(null);
      setSplitView(Boolean(uploadBlobUrl));
      setHtmlPreview(res);
    } catch (err) {
      setUploadError(err);
      showToast(err.message || 'Accessible HTML conversion failed', 'error');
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
