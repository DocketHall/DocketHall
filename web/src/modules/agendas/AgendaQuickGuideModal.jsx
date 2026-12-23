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
import ModalDialog from '../../core/ModalDialog.jsx';

/**
 * @param {{ open: boolean, onClose: () => void, onNavigate?: (hash: string) => void }} props
 *   Without `onNavigate` the preferences are named, not linked.
 */
export default function AgendaQuickGuideModal({ open, onClose, onNavigate }) {
  if (!open) return null;

  return (
    <ModalDialog
      className="modal-backdrop"
      ariaLabelledBy="agenda-quick-guide-title"
      onClose={onClose}
    >
      <div className="modal-card md" style={{ maxWidth: 'min(680px, calc(100vw - 1.5rem))' }}>
      <div className="modal-header">
        <h2 id="agenda-quick-guide-title">Clerk &amp; Councilmember Quick Guide</h2>
        <button type="button" className="btn sm" aria-label="Close dialog" onClick={onClose}>Close</button>
      </div>

      <div style={{ display: 'grid', gap: '.85rem', fontSize: '.92rem', lineHeight: 1.5 }}>
        <div style={{ background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-200)', borderRadius: 6, padding: '.75rem' }}>
          <strong style={{ color: 'var(--cd-blue-900)' }}>1. City Clerk / Staff Workflow</strong>
          <ul style={{ margin: '.4rem 0 0', paddingLeft: '1.2rem', display: 'grid', gap: '.25rem' }}>
            <li>
              <strong>Set Up Once:</strong> Configure your governing bodies, standard sections, 72-hour posting notice window, and email routing under{' '}
              {onNavigate ? (
                <button type="button" className="link-btn" onClick={() => { onClose?.(); onNavigate('#preferences-agenda'); }}>
                  Agenda Preferences
                </button>
              ) : (
                <strong>Agenda Preferences</strong>
              )}.
            </li>
            <li><strong>Build Faster with Templates:</strong> Build one standard meeting structure and click <strong>Save as Template</strong> (or <strong>Clone</strong> a past meeting) so future agendas take seconds.</li>
            <li><strong>Add Items &amp; Attachments:</strong> Add agenda items, attach PDFs/Office docs/images, or pull scheduled annual items from <strong>Submission Backlog</strong>.</li>
            <li><strong>Finalize &amp; Publish:</strong> Change the agenda category to <strong>Finalized Agendas</strong> to publish the Summary PDF, Full Packet PDF, and trigger Public Email Alerts. Editing items afterward automatically marks the agenda <strong>Amended</strong>.</li>
            <li><strong>Record Minutes &amp; Media:</strong> Enter attendance, motions, and votes in the <strong>Minutes</strong> tab (drafts carry a red <code>DRAFT</code> watermark until marked <strong>Approved</strong>) and attach a Video/Audio recording link.</li>
          </ul>
        </div>

        <div style={{ background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-200)', borderRadius: 6, padding: '.75rem' }}>
          <strong style={{ color: 'var(--cd-blue-900)' }}>2. Councilmember Workflow</strong>
          <ul style={{ margin: '.4rem 0 0', paddingLeft: '1.2rem', display: 'grid', gap: '.25rem' }}>
            <li><strong>Review Packets:</strong> View finalized <strong>Summary</strong>, <strong>Full Packet</strong>, <strong>Minutes</strong>, and meeting recordings under <strong>Finalized Agendas</strong>.</li>
            <li><strong>Propose New Items:</strong> Submit a proposed agenda item (with optional supporting files) for an upcoming meeting; staff can accept it directly onto the target agenda.</li>
          </ul>
        </div>

        <div style={{ background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-200)', borderRadius: 6, padding: '.75rem' }}>
          <strong style={{ color: 'var(--cd-blue-900)' }}>3. Public Access</strong>
          <p style={{ margin: '.4rem 0 0' }}>
            Residents can filter published agendas by <strong>Board</strong> and <strong>Year</strong> on the Public Portal, download Summary/Full Packet/Minutes PDFs, watch meeting recordings, and subscribe to automatic <strong>Public Email Alerts</strong>.
          </p>
        </div>
      </div>

      <div className="modal-footer">
        <a className="btn" href="/app/help/staff-agendas" target="_blank" rel="noreferrer">
          Read the full guide<span className="sr-only"> (opens in new tab)</span>
        </a>
        <button type="button" className="btn primary" onClick={onClose}>Got it</button>
      </div>
      </div>
    </ModalDialog>
  );
}
