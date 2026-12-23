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
import ModalDialog from '../../core/ModalDialog.jsx';
import WebVersionEditor from './WebVersionEditor.jsx';
import PreviewHeader from './PreviewHeader.jsx';
import PreviewPanes from './PreviewPanes.jsx';
import SignOff from './SignOff.jsx';

function PreviewNotices({ htmlPreview, companion, previewTarget, riskTokens }) {
  return (
    <>
      {previewTarget && (
        <p style={{ margin: '0 0 .65rem', fontSize: '.84rem' }}>
          {htmlPreview.saved
            ? 'This is the saved version. It is what residents see once approved.'
            : `This is a new conversion and is not saved.${companion ? ' The saved version has not changed.' : ''}`}
        </p>
      )}
      {htmlPreview.saved && companion?.status === 'stale' && (
        <div className="error-msg" role="alert" style={{ marginBottom: '.65rem' }}>
          The PDF changed after this version was saved, so it cannot be approved. Convert the PDF again and review the result.
        </div>
      )}
      {htmlPreview.warnings?.length > 0 && (
        <div className="error-msg" role="alert" style={{ marginBottom: '.65rem' }}>
          {htmlPreview.warnings.map((w, i) => <div key={i}>{w}</div>)}
        </div>
      )}

      <p role="note" style={{ marginBottom: '.65rem', fontSize: '.8rem' }}>
        <strong>Automated conversion:</strong> a tagged PDF keeps its headings, lists, tables and described images. An untagged or scanned PDF becomes plain text. Compare with the PDF and correct the result before publishing.
      </p>

      {riskTokens.length > 0 && (
        <div style={{ marginBottom: '.65rem', padding: '.45rem .65rem', borderRadius: '6px', background: 'var(--cd-amber-50)', border: '1px solid var(--cd-amber-200)', fontSize: '.8rem' }}>
          <strong>Verify risky values (amounts/dates):</strong>{' '}
          {riskTokens.map((tok, i) => (
            <code key={i} style={{ marginRight: '.35rem', background: 'var(--cd-amber-100)', padding: '.05rem .25rem', borderRadius: '4px' }}>{tok}</code>
          ))}
        </div>
      )}

    </>
  );
}

export default function PreviewDialog(props) {
  const { htmlPreview, setHtmlPreview, previewTarget, companion, splitView } = props;
  const signable = previewTarget && htmlPreview.saved && companion && !['approved', 'stale'].includes(companion.status);
  return (
    <ModalDialog
      className="modal-backdrop"
      ariaLabelledBy="pdf-html-preview-title"
      onClose={() => setHtmlPreview(null)}
    >
      <div className="modal-card lg" style={{ maxWidth: splitView ? 'min(1120px, calc(100vw - 1.5rem))' : 'min(780px, calc(100vw - 1.5rem))', maxHeight: 'calc(100vh - 2rem)', overflowY: 'auto' }}>
        {/* The title stays here so the dialog and the id that names it are in one file. */}
        <PreviewHeader {...props} title={<h2 id="pdf-html-preview-title" style={{ margin: 0 }}>{htmlPreview.title}</h2>} />

        <PreviewNotices {...props} />

        {previewTarget && !htmlPreview.saved && htmlPreview.html && (
          <WebVersionEditor value={htmlPreview.html} onChange={(next) => setHtmlPreview((prev) => ({ ...prev, html: next }))} />
        )}
        <PreviewPanes {...props} />

        {signable && <SignOff {...props} />}
      </div>
    </ModalDialog>
  );
}
