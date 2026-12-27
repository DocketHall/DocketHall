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


import React from 'react';
import PersonChecks from '../../core/PersonChecks.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import UploadResult from './UploadResult.jsx';
import type { UploadCheck as UploadCheckResult } from './types.js';
import type { useUploadActions, useUploadState } from './useUpload.js';
import FileInput from '../../core/FileInput.jsx';

type UploadProps = ReturnType<typeof useUploadState> & ReturnType<typeof useUploadActions>;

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

type UploadOptionsProps = Pick<UploadProps, 'uploadTitle' | 'setUploadTitle' | 'uploadLang' | 'setUploadLang' | 'uploadOcr' | 'setUploadOcr'>;

function UploadOptions({ uploadTitle, setUploadTitle, uploadLang, setUploadLang, uploadOcr, setUploadOcr }: UploadOptionsProps) {
  return (
    <>
      <div className="row">
        <div className="field field-main">
          <label htmlFor="pdf-a11y-title" className="muted hint-label">Document Title (optional)</label>
          <input
            id="pdf-a11y-title"
            type="text"
            value={uploadTitle}
            onChange={(e) => setUploadTitle(e.target.value)}
            placeholder="Defaults to filename or existing PDF title"
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="pdfaccessibilitypage-language" className="muted hint-label">Language (optional)</label>
          <input id="pdfaccessibilitypage-language"
            type="text"
            value={uploadLang}
            onChange={(e) => setUploadLang(e.target.value)}
            placeholder="Keep the PDF's own"
          />
        </div>
      </div>
      <label className="check-option">
        <input type="checkbox" checked={uploadOcr} onChange={(e) => setUploadOcr(e.target.checked)} />
        Run OCR on scanned pages lacking selectable text
      </label>
    </>
  );
}

export default function UploadTab(props: UploadProps) {
  const {
    handleUploadHtml, handleUploadRemediate, handleFileSelected, uploadError, fileRef, uploadChecking, uploadCheck,
    uploadBusy, uploadResult,
  } = props;
  return (
    <div className="card">
      <h2>Check a File</h2>
      <p className="muted">
        Check a PDF before you post it. You can convert it to a web page, or set its title and language and add text to scanned pages.
      </p>
      <form noValidate onSubmit={handleUploadHtml} className="single-column column-narrow">
        <FormError error={uploadError} fields={{ file: 'pdf-a11y-file', title: 'pdf-a11y-title', language: 'pdfaccessibilitypage-language' }} />
        <div>
          <label htmlFor="pdf-a11y-file" className="muted hint-label">PDF File<RequiredMark /></label>
          <FileInput id="pdf-a11y-file" ref={fileRef} kind="pdf_to_check" required onChange={handleFileSelected} className="w-full" />
        </div>

        <div role="status" className="muted small-text">{uploadChecking ? 'Running automatic checks…' : ''}</div>
        {uploadCheck && <UploadCheck uploadCheck={uploadCheck} />}
        {uploadCheck && <PersonChecks />}

        <UploadOptions {...props} />
          <div className="cluster">
            <BusyButton type="submit" className="btn sm primary" busy={uploadBusy}>
              Convert to a Web Page
            </BusyButton>
            <BusyButton className="btn sm" busy={uploadBusy} onClick={handleUploadRemediate}>
              {uploadBusy ? 'Processing…' : 'Fix Metadata / OCR Only'}
            </BusyButton>
          </div>
        </form>

      {uploadResult && <UploadResult {...props} uploadResult={uploadResult} />}
    </div>
  );
}
