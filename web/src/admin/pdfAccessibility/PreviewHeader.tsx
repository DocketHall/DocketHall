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
import type { Tone } from '../../core/Tag.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { WEB_VERSION_LABELS } from './constants.js';
import { savedPreview } from './previewContent.js';
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import { useDialog } from '../../core/ModalDialog.jsx';
import type { PreviewProps } from './types.js';
import { counted } from '../../core/words.js';

type HeaderProps = PreviewProps & { title: React.ReactNode };

const COMPANION_BADGES: Partial<Record<string, Tone>> = { approved: 'ok', stale: 'danger' };

function Heading({ htmlPreview, companion, previewTarget, title }: HeaderProps) {
  return (
    <div>
      {title}
      <div className="muted small-text cluster-center">
        <span>{counted(htmlPreview.page_count, 'page')}{htmlPreview.used_ocr ? ' · Text recognized from a scan' : ''}</span>
        {companion && (
          <Tag tone={COMPANION_BADGES[companion.status] || 'warn'}>
            Web version: {WEB_VERSION_LABELS[companion.status] || companion.status}
          </Tag>
        )}
        {previewTarget && companion?.status === 'approved' && (
          <a
            href={`/api/pdf/public/companions/${previewTarget.source_type}/${previewTarget.source_id}`}
            target="_blank"
            rel="noreferrer"
          >
            Public link (opens in new tab)
          </a>
        )}
      </div>
    </div>
  );
}

/** What can be done with a stored file's preview: edit, convert again or save it. */
function StoredActions({
  htmlPreview, setHtmlPreview, companion, companionBusy, previewTarget, convertStoredPdf, saveCompanionDraft, unpublishCompanion,
}: PreviewProps) {
  const { leave } = useDialog();
  return (
    <>
      {htmlPreview.saved && (
        <button
          type="button"
          className="btn sm"
          onClick={() => setHtmlPreview({
            ...htmlPreview, saved: false, editing: true, loaded_html: htmlPreview.html,
            language: companion?.language, source_sha256: companion?.repaired_source_sha256 || companion?.source_sha256, gaps: companion?.gaps,
          })}
        >
          Edit
        </button>
      )}
      {htmlPreview.saved && (
        <BusyButton className="btn sm" busy={companionBusy} onClick={() => convertStoredPdf(previewTarget)}>
          {companionBusy ? 'Working…' : 'Convert the PDF Again'}
        </BusyButton>
      )}
      {htmlPreview.saved && (companion?.status === 'approved' || companion?.published_at) && (
        <BusyButton className="btn sm" busy={companionBusy} onClick={unpublishCompanion}>Unpublish</BusyButton>
      )}
      {!htmlPreview.saved && (
        <>
          {companion && (
            <BusyButton className="btn sm" busy={companionBusy} onClick={() => leave(() => setHtmlPreview(savedPreview(companion)))}>
              Back to Saved Version
            </BusyButton>
          )}
          <BusyButton className="btn sm primary" busy={companionBusy} onClick={saveCompanionDraft}>
            {companion ? 'Replace Saved Version' : 'Save as Draft'}
          </BusyButton>
        </>
      )}
    </>
  );
}

export default function PreviewHeader(props: HeaderProps) {
  const { uploadBlobUrl, previewTarget, splitView, setSplitView, sourceUrl, showSource } = props;
  return (
    <div className="between wraps-head">
      <Heading {...props} />
      <div className="cluster">
        {uploadBlobUrl && !previewTarget && (
          <button type="button" className="btn sm" onClick={() => setSplitView((v) => !v)}>
            {splitView ? 'Single View' : 'Side-by-Side PDF'}
          </button>
        )}
        {previewTarget && !sourceUrl && (
          <button type="button" className="btn sm" onClick={() => showSource(previewTarget)}>Show the PDF Beside It</button>
        )}
        {previewTarget && <StoredActions {...props} />}
          <CloseDialogButton className="btn sm">Close</CloseDialogButton>
        </div>
      </div>
  );
}
