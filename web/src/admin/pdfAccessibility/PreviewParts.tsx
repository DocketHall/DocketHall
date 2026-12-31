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
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import { counted } from '../../core/words.js';
import { riskTokensOf } from './previewContent.js';
import type { Gap, HtmlPreview } from './types.js';

/** The title, the facts under it, and the buttons beside it. */
export function PreviewHeader({ title, preview, facts, children }: { title: React.ReactNode; preview: HtmlPreview; facts?: React.ReactNode; children?: React.ReactNode }) {
  return (
    <div className="between wraps-head">
      <div>
        {title}
        <div className="muted small-text cluster-center">
          <span>{counted(preview.page_count, 'page')}{preview.used_ocr ? ' · Text recognized from a scan' : ''}</span>
          {facts}
        </div>
      </div>
      <div className="cluster">
        {children}
        <CloseDialogButton className="btn sm">Close</CloseDialogButton>
      </div>
    </div>
  );
}

/** What to look at in any conversion. */
export function ConversionNotices({ preview }: { preview: HtmlPreview }) {
  const riskTokens = React.useMemo(() => riskTokensOf(preview), [preview]);
  return (
    <>
      {preview.warnings && preview.warnings.length > 0 && (
        <div className="error-msg gap-below" role="alert">
          {preview.warnings.map((w, i) => <div key={i}>{w}</div>)}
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
export function Unconverted({ gaps }: { gaps?: Gap[] }) {
  if (!gaps?.length) return null;
  return (
    <div className="gap-below small-text">
      <strong>Not converted. Add what matters to the text:</strong>
      <ul className="note-list">{gaps.map((g) => <li key={g.id}>{g.message}</li>)}</ul>
    </div>
  );
}

/** The dialog's card, wider when the PDF is shown beside the page. */
export function PreviewCard({ wide, children }: { wide: boolean; children: React.ReactNode }) {
  return (
    <div className="modal-card lg" style={{ maxWidth: wide ? 'min(1120px, calc(100vw - 1.5rem))' : 'min(780px, calc(100vw - 1.5rem))', maxHeight: 'calc(100vh - 2rem)', overflowY: 'auto' }}>
      {children}
    </div>
  );
}
