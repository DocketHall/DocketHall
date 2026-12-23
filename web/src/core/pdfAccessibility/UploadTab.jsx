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
import BusyButton from '../BusyButton.jsx';
import FormError from '../FormError.jsx';
import RequiredMark from '../RequiredMark.jsx';
import UploadResult from './UploadResult.jsx';

function UploadCheck({ uploadCheck }) {
  return (
    <>
      {uploadCheck && !uploadCheck.compliant && (
        <div
          role="status"
          className="u-padding-0p65rem-0p8rem u-border-radius-6px u-background-amber-50 u-border-left-4px-solid-amber-600 u-font-size-0p85rem"
        >
          <strong>Upload-time check: {uploadCheck.summary}.</strong>{' '}
          {uploadCheck.is_tagged === false && 'This PDF is untagged. '}
          Consider replacing it with a tagged export from the source file, or click <strong>Convert to Accessible HTML</strong> below.
        </div>
      )}
      {uploadCheck && uploadCheck.compliant && (
        <div
          role="status"
          className="u-padding-0p55rem-0p8rem u-border-radius-6px u-background-green-50 u-border-left-4px-solid-slate-500 u-font-size-0p85rem"
        >
          <strong>No problems found by automatic checks, needs human review.</strong>
        </div>
      )}
    </>
  );
}

function UploadOptions({ uploadTitle, setUploadTitle, uploadLang, setUploadLang, uploadOcr, setUploadOcr }) {
  return (
    <>
      <div className="u-display-grid u-grid-template-columns-2fr-1fr u-gap-0p65rem">
        <div>
          <label htmlFor="pdf-a11y-title" className="muted u-font-size-0p82rem u-display-block u-margin-bottom-0p25rem">Document Title (optional)</label>
          <input
            id="pdf-a11y-title"
            type="text"
            value={uploadTitle}
            onChange={(e) => setUploadTitle(e.target.value)}
            placeholder="Defaults to filename or existing PDF title"
          />
        </div>
        <div>
          <label htmlFor="pdfaccessibilitypage-language" className="muted u-font-size-0p82rem u-display-block u-margin-bottom-0p25rem">Language (optional)</label>
          <input id="pdfaccessibilitypage-language"
            type="text"
            value={uploadLang}
            onChange={(e) => setUploadLang(e.target.value)}
            placeholder="Keep the PDF's own"
          />
        </div>
      </div>
      <label className="u-display-inline-flex u-align-items-center u-gap-0p45rem u-font-size-0p88rem">
        <input type="checkbox" checked={uploadOcr} onChange={(e) => setUploadOcr(e.target.checked)} />
        Run OCR on scanned pages lacking selectable text
      </label>
    </>
  );
}

export default function UploadTab(props) {
  const {
    handleUploadHtml, handleUploadRemediate, handleFileSelected, uploadError, fileRef, uploadChecking, uploadCheck,
    uploadBusy, uploadResult,
  } = props;
  return (
    <div className="card">
      <h2 className="u-margin-top-0">Check &amp; Remediate Uploaded PDF</h2>
      <p className="muted u-font-size-0p88rem">
        Upload any PDF to check it immediately, convert it to Accessible HTML, or update metadata, bookmarks, and optional OCR text layers.
      </p>
      <form onSubmit={handleUploadHtml} className="u-display-grid u-grid-template-columns-minmax-0-1fr u-gap-0p75rem u-max-width-620px">
        <FormError error={uploadError} fields={{ file: 'pdf-a11y-file', title: 'pdf-a11y-title' }} />
        <div>
          <label htmlFor="pdf-a11y-file" className="muted u-font-size-0p82rem u-display-block u-margin-bottom-0p25rem">PDF File<RequiredMark /></label>
          <input id="pdf-a11y-file" ref={fileRef} type="file" accept="application/pdf,.pdf" required onChange={handleFileSelected} className="u-width-100pct u-min-width-0" />
        </div>

        {uploadChecking && <div className="muted u-font-size-0p84rem">Checking PDF accessibility…</div>}
        {uploadCheck && <UploadCheck uploadCheck={uploadCheck} />}

        <UploadOptions {...props} />
          <div className="u-display-flex u-gap-0p5rem u-flex-wrap-wrap">
            <BusyButton type="submit" className="btn sm primary" busy={uploadBusy}>
              Convert to Accessible HTML
            </BusyButton>
            <BusyButton className="btn sm" busy={uploadBusy} onClick={handleUploadRemediate}>
              {uploadBusy ? 'Processing…' : 'Fix Metadata / OCR Only'}
            </BusyButton>
          </div>
        </form>

      {uploadResult && <UploadResult {...props} />}
    </div>
  );
}
