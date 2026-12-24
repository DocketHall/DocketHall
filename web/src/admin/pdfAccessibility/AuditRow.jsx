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


import React, { useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import { Finding, summaryBadge, triageBadge } from './badges.jsx';
import { TRIAGE_LABELS, WEB_VERSION_LABELS } from './constants.js';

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
            Web version: {WEB_VERSION_LABELS[it.companion_status] || it.companion_status}
          </span>
        </div>
      )}
    </td>
  );
}

function SelectCell({ it, rowKey, selected, toggleSelected }) {
  return (
    <td data-label="Select">
      {it.triage_status !== 'archived_exempt' && (
        <input type="checkbox" aria-label={`Select ${it.title}`} checked={selected.includes(rowKey)} onChange={() => toggleSelected(rowKey)} />
      )}
    </td>
  );
}

function TriageCell({ it, rowKey, triageBusyKey, saveTriage }) {
  const stored = it.triage_status || 'active';
  const [choice, setChoice] = useState(stored);
  const [shownFor, setShownFor] = useState(stored);
  if (shownFor !== stored) { // saved, here or by a bulk change
    setShownFor(stored);
    setChoice(stored);
  }
  return (
    <td data-label="Triage" style={{ whiteSpace: 'nowrap', fontSize: '.82rem' }}>
      <div style={{ display: 'grid', gap: '.25rem' }}>
        {triageBadge(stored)}
        <select
          aria-label={`Triage status for ${it.title} `}
          value={choice}
          onChange={(e) => setChoice(e.target.value)}
          style={{ fontSize: '.76rem', padding: '.15rem .25rem', width: 'auto' }}
        >
          {Object.entries(TRIAGE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        {choice !== stored && (
          <BusyButton
            className="btn sm"
            aria-label={`Save triage status for ${it.title}`}
            busy={triageBusyKey === rowKey}
            onClick={() => saveTriage(it, choice)}
          >
            {triageBusyKey === rowKey ? 'Saving…' : 'Save'}
          </BusyButton>
        )}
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
          <div className="muted" style={{ fontSize: '.76rem', whiteSpace: 'normal', maxWidth: 180 }}>
            Reviewed by {it.human_review.reviewed_by}{it.human_review.note ? `: ${it.human_review.note}` : ''}
          </div>
        )}
      </td>
      <td data-label="Findings" style={{ fontSize: '.8rem', maxWidth: '320px' }}>
        {issues.length === 0 ? (
          <span className="muted">No problems found by automatic checks</span>
        ) : (
          issues.map((c) => (
            <div key={c.id} style={{ marginBottom: '.25rem' }}><Finding check={c} /></div>
          ))
        )}
      </td>
    </>
  );
}

function PdfFixButtons({ it, rowKey, remediatingKey, openStoredHtml, remediateStored }) {
  let fixLabel = it.is_finalized ? 'Finalized (locked)' : 'Fix metadata and OCR';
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
        aria-label={`Web version: ${it.title}`}
        onClick={() => openStoredHtml(it)}
      >
        Web version
      </button>
      <BusyButton
        className="btn sm"
        aria-label={fixName}
        title={it.is_finalized ? 'A finalized agenda’s PDF cannot be changed. Publish a web version instead.' : undefined}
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
  const { it, openReview, undoReview } = props;
  const failing = (it.checks || []).some((c) => c.status === 'fail');
  return (
    <td data-label="Actions" style={{ whiteSpace: 'nowrap' }}>
      <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap' }}>
        <PdfFixButtons {...props} />
        {it.human_review ? (
          <button type="button" className="btn sm" aria-label={`Undo review: ${it.title}`} onClick={() => undoReview(it)}>Undo review</button>
        ) : (
          <BusyButton
            className="btn sm"
            aria-label={`Mark reviewed: ${it.title}`}
            title={failing ? 'Fix the failed checks first.' : undefined}
            unavailable={failing}
            onClick={() => openReview(it)}
          >
            Mark reviewed
          </BusyButton>
        )}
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
      <SelectCell {...props} rowKey={rowKey} />
      <DocumentCell {...props} />
      <td data-label="Module" style={{ whiteSpace: 'nowrap', fontSize: '.85rem' }}>{props.it.module}</td>
      <TriageCell {...props} rowKey={rowKey} />
      <FindingsCells {...props} />
      <ActionsCell {...props} rowKey={rowKey} />
    </tr>
  );
}
