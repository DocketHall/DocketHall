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

const EDGE = { fail: 'var(--cd-red-600)', warn: 'var(--cd-amber-600)' };
const TINT = { fail: 'var(--cd-red-50)', warn: 'var(--cd-amber-50)' };

export default function UploadResult({ uploadResult, downloadRemediated }) {
  const untagged = uploadResult.remediation_scope === 'metadata_ocr_only' && !uploadResult.is_tagged;
  return (
    <div className="u-mt-110 u-pt-100 u-border-top-1px-solid-slate-200">
      <div className="between u-wrap-wrap u-gap-60 u-mb-75">
        <div className="u-display-flex u-gap-60 u-items-center u-wrap-wrap">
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
          className="u-mb-75 u-p-p55rem-p75rem u-radius-6px u-bg-amber-50 u-border-left-4px-solid-amber-600 u-fs-84"
        >
          <strong>Document is still untagged.</strong> Metadata and OCR updates alone do not add PDF structure tags (<code>/MarkInfo</code> / <code>/StructTreeRoot</code>). Screen readers will not get headings, lists, or table structure — use <strong>Convert to Accessible HTML</strong> for a WCAG-friendly companion (human review required).
        </div>
      )}
      {uploadResult.actions_taken?.length > 0 && (
        <div className="u-mb-75 u-fs-86">
          <strong>Actions applied:</strong>
          <ul className="u-m-p25rem-0-0-1p2rem">
            {uploadResult.actions_taken.map((a, i) => <li key={i}>{a}</li>)}
          </ul>
        </div>
      )}
      <div className="u-display-grid u-gap-40">
        {(uploadResult.after?.checks || []).map((c) => (
          <div
            key={c.id}
            style={{
              padding: '.45rem .65rem',
              borderRadius: '6px',
              borderLeft: `4px solid ${EDGE[c.status] || 'var(--cd-green-600)'}`,
              background: TINT[c.status] || 'var(--cd-slate-50)',
              fontSize: '.84rem',
            }}
          >
            <strong>{c.label}:</strong> {c.detail}
          </div>
        ))}
      </div>
    </div>
  );
}
