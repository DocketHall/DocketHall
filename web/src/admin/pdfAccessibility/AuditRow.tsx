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
import type { AuditItem } from './types.js';
import type { AuditView } from './useAuditActions.js';

type RowProps = AuditView & { it: AuditItem; rowKey: string };

function DocumentCell({ it }: { it: AuditItem }) {
  return (
    <td data-label="Document" className="narrow">
      <div className="strong">{it.title}</div>
      <div className="muted small-text code-text wrap-anywhere">
        {it.filename}
      </div>
      {it.companion_status && (
        <div className="gap-above">
          <span className={`badge ${it.companion_status === 'approved' ? 'active' : (it.companion_status === 'stale' ? 'disabled' : 'draft')}`}>
            Web version: {WEB_VERSION_LABELS[it.companion_status] || it.companion_status}
          </span>
        </div>
      )}
    </td>
  );
}

function SelectCell({ it, rowKey, selected, toggleSelected }: RowProps) {
  return (
    <td data-label="Select">
      {it.triage_status !== 'archived_exempt' && !it.check_only && (
        <input type="checkbox" aria-label={`Select ${it.title}`} checked={selected.includes(rowKey)} onChange={() => toggleSelected(rowKey)} />
      )}
    </td>
  );
}

function TriageCell({ it, rowKey, triageBusyKey, saveTriage }: RowProps) {
  const stored = it.triage_status || 'active';
  const [choice, setChoice] = useState<string>(stored);
  const [shownFor, setShownFor] = useState<string>(stored);
  if (shownFor !== stored) { // saved, here or by a bulk change
    setShownFor(stored);
    setChoice(stored);
  }
  if (it.check_only) {
    return <td data-label="Triage" className="small-text"><span className="muted">Not sorted</span></td>;
  }
  return (
    <td data-label="Triage" className="small-text">
      <div className="stack-md">
        {triageBadge(stored)}
        <select
          aria-label={`Triage status for ${it.title} `}
          value={choice}
          onChange={(e) => setChoice(e.target.value)}
          className="fit-width text-xs"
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
          <span className="muted small-text narrow">
            {it.exempt_reason}
          </span>
        )}
      </div>
    </td>
  );
}

function FindingsCells({ it }: { it: AuditItem }) {
  const issues = (it.checks || []).filter((c) => c.status !== 'pass');
  return (
    <>
      <td data-label="Automatic checks">
        {summaryBadge(it.summary)}
        {it.human_review && (
          <div className="muted small-text narrow">
            Reviewed by {it.human_review.reviewed_by}{it.human_review.note ? `: ${it.human_review.note}` : ''}
          </div>
        )}
      </td>
      <td data-label="Findings" className="small-text excerpt">
        {issues.length === 0 ? (
          <span className="muted">No problems found by automatic checks</span>
        ) : (
          issues.map((c) => (
            <div key={c.id} className="gap-below-sm"><Finding check={c} /></div>
          ))
        )}
      </td>
    </>
  );
}

function PdfFixButtons({ it, rowKey, remediatingKey, openStoredHtml, remediateStored }: RowProps) {
  let fixLabel = it.is_finalized ? 'Finalized (locked)' : 'Fix metadata and OCR';
  const fixName = `${fixLabel}: ${it.title}`;
  if (remediatingKey === rowKey) fixLabel = 'Updating…';
  if (it.is_pdf === false) {
    return <span className="small-text">Fix in the original program and upload again, or publish a web page.</span>;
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

function ActionsCell(props: RowProps) {
  const { it, openReview, undoReview } = props;
  const failing = (it.checks || []).some((c) => c.status === 'fail');
  if (it.check_only) {
    return <td data-label="Actions" className="small-text narrow">Checked only. Open it from its own screen.</td>;
  }
  return (
    <td data-label="Actions" className="nowrap">
      <div className="cluster">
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

export default function AuditRow(props: AuditView & { it: AuditItem }) {
  const rowKey = `${props.it.source_type}:${props.it.source_id}`;
  return (
    <tr>
      <SelectCell {...props} rowKey={rowKey} />
      <DocumentCell {...props} />
      <td data-label="Module" className="small-text">{props.it.module}</td>
      <TriageCell {...props} rowKey={rowKey} />
      <FindingsCells {...props} />
      <ActionsCell {...props} rowKey={rowKey} />
    </tr>
  );
}
