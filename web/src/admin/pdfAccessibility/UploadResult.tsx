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
import { Finding, summaryBadge } from './badges.jsx';
import type { UploadRemediation } from './types.js';

interface UploadResultProps {
  uploadResult: UploadRemediation;
  downloadRemediated: () => void;
}

const EDGE: Partial<Record<string, string>> = { fail: 'var(--cd-red-600)', warn: 'var(--cd-amber-600)' };
const TINT: Partial<Record<string, string>> = { fail: 'var(--cd-red-50)', warn: 'var(--cd-amber-50)' };

export default function UploadResult({ uploadResult, downloadRemediated }: UploadResultProps) {
  const untagged = uploadResult.remediation_scope === 'metadata_ocr_only' && !uploadResult.is_tagged;
  return (
    <div className="divided">
      <div className="between wraps-head">
        <div className="cluster-center">
          <strong>Before:</strong> {summaryBadge(uploadResult.before?.summary)}
          <span>→</span>
          <strong>After:</strong> {summaryBadge(uploadResult.after?.summary)}
          {untagged && (
            <Tag tone="danger">Metadata/OCR only — Not tagged</Tag>
          )}
        </div>
        {uploadResult.changed ? (
          <button type="button" className="btn sm primary" onClick={downloadRemediated}>
            Download Updated PDF
          </button>
        ) : (
          <span>Nothing in this file was changed, so there is no new file to download.</span>
        )}
      </div>
      {untagged && (
        <div
          role="status"
          className="box-warn box-pad small-text gap-below"
        >
          <strong>Document is still untagged.</strong> Metadata and OCR updates alone do not add PDF structure tags (<code>/MarkInfo</code> / <code>/StructTreeRoot</code>). Screen readers will not get headings, lists, or table structure — use <strong>Convert to a Web Page</strong>, then correct the result.
        </div>
      )}
      {uploadResult.actions_taken && uploadResult.actions_taken.length > 0 && (
        <div className="gap-below small-text">
          <strong>Actions applied:</strong>
          <ul className="note-list">
            {uploadResult.actions_taken.map((a, i) => <li key={i}>{a}</li>)}
          </ul>
        </div>
      )}
      <div className="stack-md">
        {(uploadResult.after?.checks || []).map((c) => (
          <div
            key={c.id}
            style={{
              padding: '.45rem .65rem',
              borderRadius: '6px',
              borderLeft: `4px solid ${EDGE[c.status] || 'var(--cd-slate-500)'}`,
              background: TINT[c.status] || 'var(--cd-slate-50)',
              fontSize: '.84rem',
            }}
          >
            <Finding check={c} />
          </div>
        ))}
      </div>
    </div>
  );
}
