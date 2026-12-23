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
import { summaryBadge } from './badges.jsx';

const EDGE = { fail: 'var(--c-red-600)', warn: 'var(--c-amber-600)' };
const TINT = { fail: 'var(--c-red-50)', warn: 'var(--c-amber-50)' };

export default function UploadResult({ uploadResult, downloadRemediated }) {
  const untagged = uploadResult.remediation_scope === 'metadata_ocr_only' && !uploadResult.is_tagged;
  return (
    <div className="u-margin-top-1p1rem u-padding-top-1rem u-border-top-1px-solid-var-border-e2e8f0">
      <div className="between u-flex-wrap-wrap u-gap-0p6rem u-margin-bottom-0p75rem">
        <div className="u-display-flex u-gap-0p6rem u-align-items-center u-flex-wrap-wrap">
          <strong>Before:</strong> {summaryBadge(uploadResult.before?.summary)}
          <span>→</span>
          <strong>After:</strong> {summaryBadge(uploadResult.after?.summary)}
          {untagged && (
            <span className="badge disabled">Metadata/OCR only — Not tagged</span>
          )}
        </div>
        <button type="button" className="btn sm primary" onClick={downloadRemediated}>
          Download Updated PDF
        </button>
      </div>
      {untagged && (
        <div
          role="status"
          className="u-margin-bottom-0p75rem u-padding-0p55rem-0p75rem u-border-radius-6px u-background-amber-50 u-border-left-4px-solid-amber-600 u-font-size-0p84rem"
        >
          <strong>Document is still untagged.</strong> Metadata and OCR updates alone do not add PDF structure tags (<code>/MarkInfo</code> / <code>/StructTreeRoot</code>). Screen readers will not get headings, lists, or table structure — use <strong>Convert to Accessible HTML</strong> for a WCAG-friendly companion (human review required).
        </div>
      )}
      {uploadResult.actions_taken?.length > 0 && (
        <div className="u-margin-bottom-0p75rem u-font-size-0p86rem">
          <strong>Actions applied:</strong>
          <ul className="u-margin-0p25rem-0-0-1p2rem">
            {uploadResult.actions_taken.map((a, i) => <li key={i}>{a}</li>)}
          </ul>
        </div>
      )}
      <div className="u-display-grid u-gap-0p4rem">
        {(uploadResult.after?.checks || []).map((c) => (
          <div
            key={c.id}
            className="u-padding-0p45rem-0p65rem u-border-radius-6px u-font-size-0p84rem" style={{ borderLeft: `4px solid ${EDGE[c.status] || 'var(--c-green-600)'}`, background: TINT[c.status] || 'var(--c-slate-50)' }}
          >
            <strong>{c.label}:</strong> {c.detail}
          </div>
        ))}
      </div>
    </div>
  );
}
