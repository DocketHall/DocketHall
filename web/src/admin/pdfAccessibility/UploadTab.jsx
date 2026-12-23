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
          style={{
            padding: '.65rem .8rem',
            borderRadius: '6px',
            background: 'var(--cd-amber-50)',
            borderLeft: '4px solid var(--cd-amber-600)',
            fontSize: '.85rem',
          }}
        >
          <strong>Upload-time check: {uploadCheck.summary}.</strong>{' '}
          {uploadCheck.is_tagged === false && 'This PDF is untagged. '}
          Consider replacing it with a tagged export from the source file, or click <strong>Convert to Accessible HTML</strong> below.
        </div>
      )}
      {uploadCheck && uploadCheck.compliant && (
        <div
          role="status"
          style={{
            padding: '.55rem .8rem',
            borderRadius: '6px',
            background: 'var(--cd-green-50)',
            borderLeft: '4px solid var(--cd-slate-500)',
            fontSize: '.85rem',
          }}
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
      <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '.65rem' }}>
        <div>
          <label htmlFor="pdf-a11y-title" className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.25rem' }}>Document Title (optional)</label>
          <input
            id="pdf-a11y-title"
            type="text"
            value={uploadTitle}
            onChange={(e) => setUploadTitle(e.target.value)}
            placeholder="Defaults to filename or existing PDF title"
          />
        </div>
        <div>
          <label htmlFor="pdfaccessibilitypage-language" className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.25rem' }}>Language (optional)</label>
          <input id="pdfaccessibilitypage-language"
            type="text"
            value={uploadLang}
            onChange={(e) => setUploadLang(e.target.value)}
            placeholder="Keep the PDF's own"
          />
        </div>
      </div>
      <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.45rem', fontSize: '.88rem' }}>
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
      <h2 style={{ marginTop: 0 }}>Check &amp; Remediate Uploaded PDF</h2>
      <p className="muted" style={{ fontSize: '.88rem' }}>
        Upload any PDF to check it immediately, convert it to Accessible HTML, or update metadata, bookmarks, and optional OCR text layers.
      </p>
      <form onSubmit={handleUploadHtml} style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)', gap: '.75rem', maxWidth: '620px' }}>
        <FormError error={uploadError} fields={{ file: 'pdf-a11y-file', title: 'pdf-a11y-title' }} />
        <div>
          <label htmlFor="pdf-a11y-file" className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.25rem' }}>PDF File<RequiredMark /></label>
          <input id="pdf-a11y-file" ref={fileRef} type="file" accept="application/pdf,.pdf" required onChange={handleFileSelected} style={{ width: '100%', minWidth: 0 }} />
        </div>

        {uploadChecking && <div className="muted" style={{ fontSize: '.84rem' }}>Checking PDF accessibility…</div>}
        {uploadCheck && <UploadCheck uploadCheck={uploadCheck} />}

        <UploadOptions {...props} />
          <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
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
