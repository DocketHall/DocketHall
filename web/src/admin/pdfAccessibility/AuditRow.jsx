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
    <td data-label="Document" style={{ maxWidth: '240px' }}>
      <div style={{ fontWeight: 600 }}>{it.title}</div>
      <div className="muted" style={{ fontSize: '.76rem', fontFamily: 'monospace', wordBreak: 'break-all' }}>
        {it.filename}
      </div>
      {it.companion_status && (
        <div style={{ marginTop: '.2rem' }}>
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
    <td data-label="Triage" style={{ whiteSpace: 'nowrap', fontSize: '.82rem' }}>
      <div style={{ display: 'grid', gap: '.25rem' }}>
        {triageBadge(it.triage_status || 'active')}
        <select
          aria-label={`Triage status for ${it.title} (saves when changed)`}
          value={it.triage_status || 'active'}
          aria-busy={triageBusyKey === rowKey}
          onChange={(e) => handleTriageSelect(it, e.target.value)}
          style={{ fontSize: '.76rem', padding: '.15rem .25rem', width: 'auto' }}
        >
          <option value="active">Active</option>
          <option value="archive_candidate">Archive cand.</option>
          <option value="archived_exempt">Exempt (archive)</option>
        </select>
        {it.exempt_reason && (
          <span className="muted" style={{ fontSize: '.72rem', maxWidth: 140, whiteSpace: 'normal' }}>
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
      <td data-label="Automatic checks" style={{ whiteSpace: 'nowrap' }}>
        {summaryBadge(it.summary)}
        {it.human_review && (
          <div className="muted" style={{ fontSize: '.76rem' }}>Reviewed by {it.human_review.reviewed_by}</div>
        )}
      </td>
      <td data-label="Findings" style={{ fontSize: '.8rem', maxWidth: '240px' }}>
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
    return <span style={{ fontSize: '.8rem', whiteSpace: 'normal' }}>Fix in the original program and upload again, or publish a web page.</span>;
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
    <td data-label="Actions" style={{ whiteSpace: 'nowrap' }}>
      <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap' }}>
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
      <td data-label="Module" style={{ whiteSpace: 'nowrap', fontSize: '.85rem' }}>{props.it.module}</td>
      <TriageCell {...props} rowKey={rowKey} />
      <FindingsCells {...props} />
      <ActionsCell {...props} rowKey={rowKey} />
    </tr>
  );
}
