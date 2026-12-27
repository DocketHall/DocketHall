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
import Tag from '../../core/Tag.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import WebVersionEditor from './WebVersionEditor.jsx';
import PreviewHeader from './PreviewHeader.jsx';
import PreviewPanes from './PreviewPanes.jsx';
import { isEdited } from './previewContent.js';
import SignOff from './SignOff.jsx';
import type { Gap, PreviewProps } from './types.js';

function PreviewNotices({ htmlPreview, companion, previewTarget, riskTokens }: PreviewProps) {
  return (
    <>
      {previewTarget && (
        <p className="gap-below flush-top small-text">
          {htmlPreview.saved
            ? (companion?.status === 'approved' ? 'This is the published web version.' : 'This is the saved web version. Residents see it once it is approved.')
            : `This is a new conversion and is not saved.${companion ? ' The saved version has not changed.' : ''}`}
        </p>
      )}
      {htmlPreview.saved && companion?.status === 'stale' && (
        <div className="error-msg gap-below" role="alert">
          {companion.repaired_source_sha256
            ? 'The PDF was fixed after this version was saved, but its content is the same. Select Edit, check the text, save it for the new file, then approve it.'
            : 'The PDF changed after this version was saved, so it cannot be approved. Convert the PDF again and review the result.'}
        </div>
      )}
      {htmlPreview.saved && companion?.status === 'draft' && companion.is_unedited_conversion && (
        <div className="error-msg gap-below" role="note">
          Nobody has edited this automatic conversion, so it cannot be approved. Select Edit, correct it against the PDF, and save it.
        </div>
      )}
      {htmlPreview.warnings && htmlPreview.warnings.length > 0 && (
        <div className="error-msg gap-below" role="alert">
          {htmlPreview.warnings.map((w, i) => <div key={i}>{w}</div>)}
        </div>
      )}

      <p role="note" className="gap-below small-text">
        <strong>Automated conversion:</strong> a tagged PDF keeps its headings, lists, tables and described images. An untagged or scanned PDF becomes plain text. Compare with the PDF and correct the result before publishing.
      </p>

      {riskTokens.length > 0 && (
        <div className="box-warn box-pad gap-below small-text">
          <strong>Verify risky values (amounts/dates):</strong>{' '}
          {riskTokens.map((tok, i) => (
            <Tag key={i} tone="warn" className="gap-right"><code>{tok}</code></Tag>
          ))}
        </div>
      )}

    </>
  );
}

/** What the conversion left out, while it can still be added. The sign-off asks about each item again. */
function Unconverted({ gaps }: { gaps?: Gap[] }) {
  if (!gaps?.length) return null;
  return (
    <div className="gap-below small-text">
      <strong>Not converted. Add what matters to the text:</strong>
      <ul className="note-list">{gaps.map((g) => <li key={g.id}>{g.message}</li>)}</ul>
    </div>
  );
}

/** The notes stored with the saved version: from its draft and from each approval. Only staff are sent them. */
function VersionNotes({ htmlPreview, companion, previewTarget }: PreviewProps) {
  const notes = companion?.review_notes;
  // A new conversion of the PDF is not the version the notes are about
  if (!previewTarget || !notes?.length || !(htmlPreview.saved || htmlPreview.editing)) return null;
  return (
    <section className="gap-above small-text" aria-labelledby="pdf-version-notes-title">
      <h3 id="pdf-version-notes-title" className="subheading flush-top">Notes kept with this web version</h3>
      <p className="muted flush">Oldest first, each starting with the date it was added. Some may be about earlier text. Residents do not see these notes.</p>
      <ul className="note-list">{notes.map((note, i) => <li key={i}>{note}</li>)}</ul>
    </section>
  );
}

export default function PreviewDialog(props: PreviewProps) {
  const { htmlPreview, setHtmlPreview, previewTarget, companion, splitView, saveError } = props;
  const signable = previewTarget && htmlPreview.saved && companion && !['approved', 'stale'].includes(companion.status)
    && !companion.is_unedited_conversion;
  return (
    <ModalDialog
      className="modal-backdrop"
      ariaLabelledBy="pdf-html-preview-title"
      onClose={() => setHtmlPreview(null)}
      unsaved={isEdited(htmlPreview)}
    >
      <div className="modal-card lg" style={{ maxWidth: splitView ? 'min(1120px, calc(100vw - 1.5rem))' : 'min(780px, calc(100vw - 1.5rem))', maxHeight: 'calc(100vh - 2rem)', overflowY: 'auto' }}>
        {/* The title stays here so the dialog and the id that names it are in one file. */}
        <PreviewHeader {...props} title={<h2 id="pdf-html-preview-title" className="flush">{htmlPreview.title}</h2>} />

        <PreviewNotices {...props} />

        {!htmlPreview.saved && <FormError error={saveError} />}
        {!signable && <Unconverted gaps={htmlPreview.saved ? companion?.gaps : htmlPreview.gaps} />}
        {previewTarget && !htmlPreview.saved && htmlPreview.html && (
          <>
            <Field label="Language of the document" hint="For example: en for English, es for Spanish. Screen readers use it to choose a voice." required>
              <input name="language" type="text" maxLength={24} value={htmlPreview.language || ''} onChange={(e) => { const { value } = e.target; setHtmlPreview((prev) => ({ ...prev, language: value })); }} />
            </Field>
            <WebVersionEditor value={htmlPreview.html} onChange={(next) => setHtmlPreview((prev) => ({ ...prev, html: next }))} />
          </>
        )}
        <PreviewPanes {...props} />
        <VersionNotes {...props} />

        {signable && <SignOff {...props} />}
      </div>
    </ModalDialog>
  );
}
