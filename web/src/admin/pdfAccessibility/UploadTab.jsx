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
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import UploadResult from './UploadResult.jsx';

function UploadCheck({ uploadCheck }) {
  return (
    <>
      {uploadCheck && !uploadCheck.compliant && (
        <div
          role="status"
          className="u-p-p75rem-p75rem u-radius-6px u-bg-amber-50 u-border-left-4px-solid-amber-600 u-fs-85"
        >
          <strong>Upload-time check: {uploadCheck.summary}.</strong>{' '}
          {uploadCheck.is_tagged === false && 'This PDF is untagged. '}
          Consider replacing it with a tagged export from the source file, or select <strong>Convert to a Web Page</strong> below.
        </div>
      )}
      {uploadCheck && uploadCheck.compliant && (
        <div
          role="status"
          className="u-p-p5rem-p75rem u-radius-6px u-bg-slate-50 u-border-left-4px-solid-slate-500 u-fs-85"
        >
          <strong>Automatic checks found no problems.</strong> They cannot tell whether the file is accessible: a person must review it.
        </div>
      )}
    </>
  );
}

function UploadOptions({ uploadTitle, setUploadTitle, uploadLang, setUploadLang, uploadOcr, setUploadOcr }) {
  return (
    <>
      <div className="u-display-grid u-cols-2fr-1fr u-gap-75">
        <div>
          <label htmlFor="pdf-a11y-title" className="muted u-fs-80 u-block u-mb-25">Document Title (optional)</label>
          <input
            id="pdf-a11y-title"
            type="text"
            value={uploadTitle}
            onChange={(e) => setUploadTitle(e.target.value)}
            placeholder="Defaults to filename or existing PDF title"
          />
        </div>
        <div>
          <label htmlFor="pdfaccessibilitypage-language" className="muted u-fs-80 u-block u-mb-25">Language (optional)</label>
          <input id="pdfaccessibilitypage-language"
            type="text"
            value={uploadLang}
            onChange={(e) => setUploadLang(e.target.value)}
            placeholder="Keep the PDF's own"
          />
        </div>
      </div>
      <label className="u-display-inline-flex u-items-center u-gap-50 u-fs-90">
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
      <h2 className="u-mt-0">Check a File</h2>
      <p className="muted u-fs-90">
        Check a PDF before you post it. You can convert it to a web page, or set its title and language and add text to scanned pages.
      </p>
      <form noValidate onSubmit={handleUploadHtml} className="u-display-grid u-cols-minmax-0-1fr u-gap-75 u-maxw-620px">
        <FormError error={uploadError} fields={{ file: 'pdf-a11y-file', title: 'pdf-a11y-title' }} />
        <div>
          <label htmlFor="pdf-a11y-file" className="muted u-fs-80 u-block u-mb-25">PDF File<RequiredMark /></label>
          <input id="pdf-a11y-file" ref={fileRef} type="file" accept="application/pdf,.pdf" required onChange={handleFileSelected} className="u-w-full u-minw-0" />
        </div>

        <div role="status" className="muted u-fs-85">{uploadChecking ? 'Running automatic checks…' : ''}</div>
        {uploadCheck && <UploadCheck uploadCheck={uploadCheck} />}

        <UploadOptions {...props} />
          <div className="u-display-flex u-gap-50 u-wrap-wrap">
            <BusyButton type="submit" className="btn sm primary" busy={uploadBusy}>
              Convert to a Web Page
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
