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


import React, { useEffect, useState } from 'react';
import { api } from '../../core/api.js';
import PersonChecks from '../../core/PersonChecks.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import UploadResult from './UploadResult.jsx';
import type { UploadCheck as UploadCheckResult } from './types.js';
import FileInput from '../../core/FileInput.jsx';
import { useAppForm } from '../../core/form.js';
import { validationError } from '../../core/http.js';
import { useToast } from '../../core/toast.jsx';
import { counted } from '../../core/words.js';
import type { ConvertedDocumentOut, PdfUploadCheckOut, UploadRemediationOut } from '../../core/apiTypes/index.js';

/** Each thing the checks found, in words: what failed and how to correct it, then what to look at. */
function Findings({ uploadCheck }: { uploadCheck: UploadCheckResult }) {
  const warnings = (uploadCheck.checks || []).filter((c) => c.status === 'warn').map((c) => c.detail);
  const found = [...(uploadCheck.problems || []), ...warnings];
  if (!found.length) return null;
  return <ul className="note-list">{found.map((text) => <li key={text}>{text}</li>)}</ul>;
}

function UploadCheck({ uploadCheck }: { uploadCheck: UploadCheckResult }) {
  if (!uploadCheck.compliant) {
    return (
      <div role="status" className="box-warn box-pad small-text">
        <strong>Upload-time check: {uploadCheck.summary}.</strong>
        <Findings uploadCheck={uploadCheck} />
        {uploadCheck.is_tagged === false && (
          <>
            This PDF is untagged. Consider replacing it with a tagged export from the source file, or
            select <strong>Convert to a Web Page</strong> below.
          </>
        )}
      </div>
    );
  }
  const clean = !(uploadCheck.checks || []).some((c) => c.status === 'warn');
  return (
    <div role="status" className="surface box-pad small-text">
      <strong>{clean ? 'Automatic checks found no problems.' : 'Automatic checks found nothing that fails, but look at this:'}</strong>
      <Findings uploadCheck={uploadCheck} />
      {' '}Automatic checks cannot tell whether the file is accessible: a person must review it.
    </div>
  );
}

const noFile = () => validationError([{ loc: ['body', 'file'], msg: 'Select a PDF file first.' }]);

function download(result: UploadRemediationOut) {
  if (!result.pdf_base64) return;
  const bin = atob(result.pdf_base64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
  const url = URL.createObjectURL(new Blob([bytes], { type: 'application/pdf' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = result.filename || 'remediated.pdf';
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/** Either button sends the form: one makes a web page of the file, the other mends the file itself. */
async function sendFile({ file, title, language, run_ocr, wanted }: UploadForm) {
  if (!file) throw noFile();
  const body = new FormData();
  body.append('file', file);
  body.append('title', title.trim());
  if (wanted === 'web') return { converted: await api<ConvertedDocumentOut>('/api/pdf/accessible-html', { method: 'POST', body }) };
  body.append('language', language.trim());
  body.append('run_ocr', run_ocr ? 'true' : 'false');
  return { fixed: await api<UploadRemediationOut>('/api/pdf/remediate', { method: 'POST', body }) };
}

interface UploadForm { file: File | null; title: string; language: string; run_ocr: boolean; wanted: 'web' | 'fix' }

const BLANK: UploadForm = { file: null, title: '', language: '', run_ocr: true, wanted: 'web' };

interface UploadTabProps {
  /** Shows the web page beside the file, which is at `uploadUrl` in this browser. */
  onConverted: (converted: ConvertedDocumentOut, uploadUrl: string) => void;
}

export default function UploadTab({ onConverted }: UploadTabProps) {
  const showToast = useToast();
  const [fileUrl, setFileUrl] = useState('');
  const [checking, setChecking] = useState(false);
  const [check, setCheck] = useState<UploadCheckResult | null>(null);
  const [fixed, setFixed] = useState<UploadRemediationOut | null>(null);
  useEffect(() => () => { if (fileUrl) URL.revokeObjectURL(fileUrl); }, [fileUrl]);

  const form = useAppForm({
    values: BLANK,
    within: '/app/pdf-accessibility',
    send: sendFile,
    done: ({ converted, fixed: res }) => {
      if (converted) onConverted(converted, fileUrl);
      if (!res) return;
      setFixed(res);
      const left = res.remaining_problems?.length || 0;
      const outcome = res.changed ? 'The updated file is ready.' : 'Nothing in this file was changed.';
      showToast(left ? `${outcome} ${counted(left, 'problem remains', 'problems remain')}.` : `${outcome} It still needs human review.`, left ? 'warning' : 'ok');
    },
  });

  async function chooseFile(file: File | null) {
    form.set('file', file);
    form.setError(null);
    setCheck(null);
    setFixed(null);
    setChecking(Boolean(file));
    setFileUrl(file ? URL.createObjectURL(file) : '');
    if (!file) return;
    const stillChosen = () => form.getValues('file') === file;
    try {
      const body = new FormData();
      body.append('file', file);
      const answer = await api<PdfUploadCheckOut>('/api/pdf/check', { method: 'POST', body });
      if (stillChosen()) setCheck(answer);
    } catch (err) {
      if (stillChosen()) form.setError(err);
    } finally {
      if (stillChosen()) setChecking(false);
    }
  }

  return (
    <div className="card">
      <h2>Check a File</h2>
      <p className="muted">
        Check a PDF before you post it. You can convert it to a web page, or set its title and language and add text to scanned pages.
      </p>
      <Form of={form} noValidate className="single-column column-narrow" fields={{ file: 'pdf-a11y-file', title: 'pdf-a11y-title', language: 'pdfaccessibilitypage-language' }}>
        <div>
          <label htmlFor="pdf-a11y-file" className="muted hint-label">PDF File<RequiredMark /></label>
          <FileInput id="pdf-a11y-file" kind="pdf_to_check" required onChange={(e) => chooseFile(e.target.files?.[0] ?? null)} className="w-full" />
        </div>

        <div role="status" className="muted small-text">{checking ? 'Running automatic checks…' : ''}</div>
        {check && <UploadCheck uploadCheck={check} />}
        {check && <PersonChecks />}

        <div className="row">
          <div className="field field-main">
            <label htmlFor="pdf-a11y-title" className="muted hint-label">Document Title (optional)</label>
            <input id="pdf-a11y-title" type="text" placeholder="Defaults to filename or existing PDF title" {...form.register('title')} />
          </div>
          <div className="field field-sm">
            <label htmlFor="pdfaccessibilitypage-language" className="muted hint-label">Language (optional)</label>
            <input id="pdfaccessibilitypage-language" type="text" placeholder="Keep the PDF's own" {...form.register('language')} />
          </div>
        </div>
        <label className="check-option">
          <input type="checkbox" {...form.register('run_ocr')} />
          Run OCR on scanned pages lacking selectable text
        </label>
        <div className="cluster">
          <BusyButton type="submit" className="btn sm primary" busy={form.busy} onClick={() => form.set('wanted', 'web')}>
            Convert to a Web Page
          </BusyButton>
          <BusyButton type="submit" className="btn sm" busy={form.busy} onClick={() => { setFixed(null); form.set('wanted', form.getValues('file') ? 'fix' : 'web'); }}>
            {form.busy ? 'Processing…' : 'Fix Metadata / OCR Only'}
          </BusyButton>
        </div>
      </Form>

      {fixed && <UploadResult uploadResult={fixed} downloadRemediated={() => download(fixed)} />}
    </div>
  );
}
