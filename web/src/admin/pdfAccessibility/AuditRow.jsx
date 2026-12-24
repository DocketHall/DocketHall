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
import { summaryBadge, triageBadge } from './badges.jsx';

function DocumentCell({ it }) {
  return (
    <td data-label="Document" className="u-maxw-240px">
      <div className="u-fw-600">{it.title}</div>
      <div className="muted u-fs-76 u-font-family-monospace u-word-break-break-all">
        {it.filename}
      </div>
      {it.companion_status && (
        <div className="u-mt-20">
          <span className={`badge ${it.companion_status === 'approved' ? 'active' : (it.companion_status === 'stale' ? 'disabled' : 'draft')}`}>
            Companion: {it.companion_status}
          </span>
        </div>
      )}
    </td>
  );
}

function TriageCell({ it, rowKey, triageBusyKey, handleTriageSelect }) {
  return (
    <td data-label="Triage" className="u-white-space-nowrap u-fs-82">
      <div className="u-display-grid u-gap-25">
        {triageBadge(it.triage_status || 'active')}
        <select
          aria-label={`Triage status for ${it.title} (saves when changed)`}
          value={it.triage_status || 'active'}
          aria-busy={triageBusyKey === rowKey}
          onChange={(e) => handleTriageSelect(it, e.target.value)}
          className="u-fs-76 u-p-p15rem-p25rem u-w-auto"
        >
          <option value="active">Active</option>
          <option value="archive_candidate">Archive cand.</option>
          <option value="archived_exempt">Exempt (archive)</option>
        </select>
        {it.exempt_reason && (
          <span className="muted u-fs-72 u-maxw-140px u-white-space-normal">
            {it.exempt_reason}
          </span>
        )}
      </div>
    </td>
  );
}

function FindingsCells({ it }) {
  const issues = (it.checks || []).filter((c) => c.status !== 'pass');
  return (
    <>
      <td data-label="Automatic checks" className="u-white-space-nowrap">
        {summaryBadge(it.summary)}
        {it.human_review && (
          <div className="muted u-fs-76">Reviewed by {it.human_review.reviewed_by}</div>
        )}
      </td>
      <td data-label="Findings" className="u-fs-80 u-maxw-240px">
        {issues.length === 0 ? (
          <span className="muted">No problems found by automatic checks</span>
        ) : (
          issues.map((c) => (
            <div key={c.id} style={{ color: c.status === 'fail' ? 'var(--cd-red-800)' : 'var(--cd-amber-800)' }}>
              • {c.label}
            </div>
          ))
        )}
      </td>
    </>
  );
}

function PdfFixButtons({ it, rowKey, remediatingKey, openStoredHtml, remediateStored }) {
  let fixLabel = it.is_finalized ? 'Finalized (Immutable)' : 'Fix metadata and OCR';
  const fixName = `${fixLabel}: ${it.title}`;
  if (remediatingKey === rowKey) fixLabel = 'Updating…';
  if (it.is_pdf === false) {
    return <span className="u-fs-80 u-white-space-normal">Fix in the original program and upload again, or publish a web page.</span>;
  }
  return (
    <>
      <button
        type="button"
        className={`btn sm${it.is_tagged === false || it.is_finalized ? ' primary' : ''}`}
        aria-label={`Accessible HTML: ${it.title}`}
        onClick={() => openStoredHtml(it)}
      >
        Accessible HTML
      </button>
      <BusyButton
        className="btn sm"
        aria-label={fixName}
        title={it.is_finalized ? 'Finalized agenda PDF is immutable — use Accessible HTML to publish a web version.' : undefined}
        busy={remediatingKey === rowKey}
        unavailable={Boolean(it.is_finalized)}
        onClick={() => remediateStored(it)}
      >
        {fixLabel}
      </BusyButton>
    </>
  );
}

function ActionsCell(props) {
  const { it, rowKey, reviewBusyKey, markReviewed } = props;
  return (
    <td data-label="Actions" className="u-white-space-nowrap">
      <div className="u-display-flex u-gap-40 u-wrap-wrap">
        <PdfFixButtons {...props} />
        <BusyButton
          className="btn sm"
          aria-label={`Mark reviewed: ${it.title}`}
          busy={reviewBusyKey === rowKey}
          onClick={() => markReviewed(it)}
        >
          Mark reviewed
        </BusyButton>
        {it.has_original && (
          <a href={`/api/pdf/audit/${it.source_type}/${it.source_id}/original`} target="_blank" rel="noreferrer">
            Original file<span className="sr-only">: {it.title} (opens in new tab)</span>
          </a>
        )}
      </div>
    </td>
  );
}

export default function AuditRow(props) {
  const rowKey = `${props.it.source_type}:${props.it.source_id}`;
  return (
    <tr>
      <DocumentCell {...props} />
      <td data-label="Module" className="u-white-space-nowrap u-fs-85">{props.it.module}</td>
      <TriageCell {...props} rowKey={rowKey} />
      <FindingsCells {...props} />
      <ActionsCell {...props} rowKey={rowKey} />
    </tr>
  );
}
