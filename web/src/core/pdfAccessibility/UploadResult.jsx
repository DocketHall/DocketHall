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
    <div style={{ marginTop: '1.1rem', paddingTop: '1rem', borderTop: '1px solid var(--cd-slate-200)' }}>
      <div className="between" style={{ flexWrap: 'wrap', gap: '.6rem', marginBottom: '.75rem' }}>
        <div style={{ display: 'flex', gap: '.6rem', alignItems: 'center', flexWrap: 'wrap' }}>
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
          style={{
            marginBottom: '.75rem',
            padding: '.55rem .75rem',
            borderRadius: '6px',
            background: 'var(--cd-amber-50)',
            borderLeft: '4px solid var(--cd-amber-600)',
            fontSize: '.84rem',
          }}
        >
          <strong>Document is still untagged.</strong> Metadata and OCR updates alone do not add PDF structure tags (<code>/MarkInfo</code> / <code>/StructTreeRoot</code>). Screen readers will not get headings, lists, or table structure — use <strong>Convert to Accessible HTML</strong> for a WCAG-friendly companion (human review required).
        </div>
      )}
      {uploadResult.actions_taken?.length > 0 && (
        <div style={{ marginBottom: '.75rem', fontSize: '.86rem' }}>
          <strong>Actions applied:</strong>
          <ul style={{ margin: '.25rem 0 0 1.2rem' }}>
            {uploadResult.actions_taken.map((a, i) => <li key={i}>{a}</li>)}
          </ul>
        </div>
      )}
      <div style={{ display: 'grid', gap: '.4rem' }}>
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
