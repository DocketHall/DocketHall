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
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';

interface AgendaQuickGuideModalProps {
  onClose: () => void;
  onNavigate?: (hash: string) => void;
}

/** Without `onNavigate` the preferences are named, not linked. */
export default function AgendaQuickGuideModal({ onClose, onNavigate }: AgendaQuickGuideModalProps) {
  return (
    <ModalDialog
      className="modal-backdrop"
      ariaLabelledBy="agenda-quick-guide-title"
      onClose={onClose}
    >
      <div className="modal-card md">
      <ModalHeader id="agenda-quick-guide-title">Clerk &amp; Councilmember Quick Guide</ModalHeader>

      <div className="stack small-text">
        <div className="surface box-pad">
          <strong className="text-link">1. City Clerk / Staff Workflow</strong>
          <ul className="indented-list small-text">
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
            <li><strong>Build Faster with Templates:</strong> Build one standard meeting structure and click <strong>Save as Template</strong> (or let <strong>New Agenda</strong> bring over the last meeting&rsquo;s items) so future agendas take seconds.</li>
            <li><strong>Add Items &amp; Attachments:</strong> Add agenda items, attach PDFs/Office docs/images, or pull scheduled annual items from the to-do list under <strong>Proposals</strong>.</li>
            <li><strong>Publish:</strong> Open <strong>Packet &amp; Publish</strong>, fix what the checklist names and select <strong>Publish Agenda</strong>. Subscribers get an email. Afterward, only a late item can be added, with a reason, and a change to an item&rsquo;s wording marks the agenda <strong>Amended</strong>.</li>
            <li><strong>Record Minutes &amp; Media:</strong> Enter attendance, motions, and votes in the <strong>Meeting &amp; Minutes</strong> tab (drafts carry a red <code>DRAFT</code> watermark until marked <strong>Approved</strong>) and attach a Video/Audio recording link.</li>
          </ul>
        </div>

        <div className="surface box-pad">
          <strong className="text-link">2. Councilmember Workflow</strong>
          <ul className="indented-list small-text">
            <li><strong>Review Packets:</strong> View published <strong>Summary</strong>, <strong>Full Packet</strong>, <strong>Minutes</strong>, and meeting recordings under <strong>Published Agendas</strong>.</li>
            <li><strong>Propose New Items:</strong> Submit a proposed agenda item (with optional supporting files) for an upcoming meeting; staff can accept it directly onto the target agenda.</li>
          </ul>
        </div>

        <div className="surface box-pad">
          <strong className="text-link">3. Public Access</strong>
          <p className="flush-bottom gap-above-sm">
            Residents can filter published agendas by <strong>Board</strong> and <strong>Year</strong> on the Public Portal, download Summary/Full Packet/Minutes PDFs, watch meeting recordings, and subscribe to automatic <strong>Public Email Alerts</strong>.
          </p>
        </div>
      </div>

      <div className="modal-footer">
        <a className="btn" href="/app/help/staff-agendas" target="_blank" rel="noreferrer">
          Read the full guide<span className="sr-only"> (opens in new tab)</span>
        </a>
        <CloseDialogButton className="btn primary">Got it</CloseDialogButton>
      </div>
      </div>
    </ModalDialog>
  );
}
