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
import Tag from '../../core/Tag.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { ShowToast } from '../../core/toast.jsx';
import { useRowDraft } from '../../core/useRowDraft.js';
import { Finding, summaryBadge, triageBadge } from './badges.jsx';
import { TRIAGE_LABELS, WEB_VERSION_LABELS } from './constants.js';
import { putTriage, sayTriaged } from './triage.js';
import type { AuditItem } from './types.js';

/** What a row opens on the page. */
export interface RowActions {
  onExempt: (item: AuditItem) => void;
  onReview: (item: AuditItem) => void;
  onOpenVersion: (item: AuditItem) => void;
}

interface AuditRowProps extends RowActions {
  it: AuditItem;
  selected: boolean;
  onSelect: (item: AuditItem) => void;
  /** Changes when several files were set together. */
  sortedTogether: number;
  repairing: boolean;
  onRepair: (item: AuditItem) => void;
}

function DocumentCell({ it }: { it: AuditItem }) {
  return (
    <td data-label="Document" className="narrow">
      <div className="strong">{it.title}</div>
      <div className="muted small-text code-text wrap-anywhere">
        {it.filename}
      </div>
      {it.companion_status && (
        <div className="gap-above">
          <Tag tone={it.companion_status === 'approved' ? 'ok' : (it.companion_status === 'stale' ? 'danger' : 'warn')}>
            Web version: {WEB_VERSION_LABELS[it.companion_status] || it.companion_status}
          </Tag>
        </div>
      )}
    </td>
  );
}

function SelectCell({ it, selected, onSelect }: Pick<AuditRowProps, 'it' | 'selected' | 'onSelect'>) {
  return (
    <td data-label="Select">
      {it.triage_status !== 'archived_exempt' && !it.check_only && (
        <input type="checkbox" aria-label={`Select ${it.title}`} checked={selected} onChange={() => onSelect(it)} />
      )}
    </td>
  );
}

function TriageCell({ it, onExempt }: Pick<AuditRowProps, 'it' | 'onExempt'>) {
  const showToast = useToast();
  const stored = it.triage_status || 'active';
  const choice = useRowDraft<string>(stored, it);
  const [saving, setSaving] = useState(false);

  const save = async () => {
    if (choice.value === 'archived_exempt') {
      onExempt(it);
      return;
    }
    if (stored === 'archived_exempt' && !(await confirmAction({
      title: `Remove the exemption of "${it.title}"?`,
      message: 'The exemption and its reason will be removed. To exempt the file again, somebody must confirm every condition again.',
      confirmLabel: 'Remove exemption',
      danger: true,
    }))) return;
    setSaving(true);
    try {
      await putTriage(it, { triage_status: choice.value, exempt_reason: '' });
      sayTriaged(showToast, it, choice.value);
      await refresh('/api/pdf/audit');
    } catch (err) {
      showToast((err as Error).message || 'The triage status could not be saved', 'error');
    } finally {
      setSaving(false);
    }
  };

  if (it.check_only) {
    return <td data-label="Triage" className="small-text"><span className="muted">Not sorted</span></td>;
  }
  return (
    <td data-label="Triage" className="small-text">
      <div className="stack-md">
        {triageBadge(stored)}
        <select
          aria-label={`Triage status for ${it.title} `}
          value={choice.value}
          onChange={(e) => choice.set(e.target.value)}
          className="fit-width text-xs"
        >
          {Object.entries(TRIAGE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        {choice.changed && (
          <BusyButton
            className="btn sm"
            aria-label={`Save triage status for ${it.title}`}
            busy={saving}
            onClick={() => choice.commit(save)}
          >
            {saving ? 'Saving…' : 'Save'}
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

function PdfFixButtons({ it, repairing, onRepair, onOpenVersion }: Pick<AuditRowProps, 'it' | 'repairing' | 'onRepair' | 'onOpenVersion'>) {
  let fixLabel = it.is_finalized ? 'Finalized (locked)' : 'Fix metadata and OCR';
  const fixName = `${fixLabel}: ${it.title}`;
  if (repairing) fixLabel = 'Updating…';
  if (it.is_pdf === false) {
    return <span className="small-text">Fix in the original program and upload again, or publish a web page.</span>;
  }
  return (
    <>
      <button
        type="button"
        className={`btn sm${it.is_tagged === false || it.is_finalized ? ' primary' : ''}`}
        aria-label={`Web version: ${it.title}`}
        onClick={() => onOpenVersion(it)}
      >
        Web version
      </button>
      <BusyButton
        className="btn sm"
        aria-label={fixName}
        title={it.is_finalized ? 'A finalized agenda’s PDF cannot be changed. Publish a web version instead.' : undefined}
        busy={repairing}
        unavailable={Boolean(it.is_finalized)}
        onClick={() => onRepair(it)}
      >
        {fixLabel}
      </BusyButton>
    </>
  );
}

/** Takes back the record that a person checked a file. */
async function undoReview(item: AuditItem, reviewedBy: string, showToast: ShowToast) {
  if (!(await confirmAction({
    title: `Undo the review of "${item.title}"?`,
    message: `The review by ${reviewedBy} will be removed. The audit log keeps a copy.`,
    confirmLabel: 'Undo Review',
    danger: true,
  }))) return;
  try {
    await api(`/api/pdf/reviews/${item.source_type}/${item.source_id}`, { method: 'DELETE' });
    showToast(`Removed the review of "${item.title}"`, 'ok');
    await refresh('/api/pdf/audit');
  } catch (err) {
    showToast((err as Error).message || 'The review could not be removed', 'error');
  }
}

function ActionsCell({ it, repairing, onRepair, onOpenVersion, onReview }: Pick<AuditRowProps, 'it' | 'repairing' | 'onRepair' | 'onOpenVersion' | 'onReview'>) {
  const showToast = useToast();
  const review = it.human_review;
  const failing = (it.checks || []).some((c) => c.status === 'fail');
  if (it.check_only) {
    return <td data-label="Actions" className="small-text narrow">Checked only. Open it from its own screen.</td>;
  }
  return (
    <td data-label="Actions" className="nowrap">
      <div className="cluster">
        <PdfFixButtons it={it} repairing={repairing} onRepair={onRepair} onOpenVersion={onOpenVersion} />
        {review ? (
          <button type="button" className="btn sm" aria-label={`Undo review: ${it.title}`} onClick={() => undoReview(it, review.reviewed_by, showToast)}>Undo review</button>
        ) : (
          <BusyButton
            className="btn sm"
            aria-label={`Mark reviewed: ${it.title}`}
            title={failing ? 'Fix the failed checks first.' : undefined}
            unavailable={failing}
            onClick={() => onReview(it)}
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

export default function AuditRow({ it, selected, onSelect, sortedTogether, repairing, onRepair, onExempt, onReview, onOpenVersion }: AuditRowProps) {
  return (
    <tr>
      <SelectCell it={it} selected={selected} onSelect={onSelect} />
      <DocumentCell it={it} />
      <td data-label="Module" className="small-text">{it.module}</td>
      <TriageCell key={sortedTogether} it={it} onExempt={onExempt} />
      <FindingsCells it={it} />
      <ActionsCell it={it} repairing={repairing} onRepair={onRepair} onOpenVersion={onOpenVersion} onReview={onReview} />
    </tr>
  );
}
