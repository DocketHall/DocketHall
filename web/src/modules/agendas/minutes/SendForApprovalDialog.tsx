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
import Field from '../../../core/Field.jsx';
import RequiredMark from '../../../core/RequiredMark.jsx';
import ModalDialog from '../../../core/ModalDialog.jsx';
import CloseDialogButton from '../../../core/CloseDialogButton.jsx';
import { formatDateOnly } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import type useSendForApproval from './useSendForApproval.js';

interface SendForApprovalDialogProps {
  approval: ReturnType<typeof useSendForApproval>;
}

export default function SendForApprovalDialog({ approval }: SendForApprovalDialogProps) {
  const {
    setSendModalOpen, targetAgendas, targetAgendaId, setTargetAgendaId, sendSection, setSendSection,
    sendTitle, setSendTitle, sendMotion, setSendMotion, sendSectionsList, sendingApproval, sendErr,
    handleSendForApproval,
  } = approval;
  return (
    <ModalDialog className="modal-backdrop" ariaLabel="Send Minutes to Agenda for Approval" onClose={() => setSendModalOpen(false)} busy={sendingApproval}>
      <div className="modal-card modal-medium">
        <div className="between gap-below">
          <h2 className="card-title">Send Minutes to Agenda for Approval</h2>
          <CloseDialogButton className="btn sm">Close</CloseDialogButton>
        </div>
        <p className="muted flush-top small-text">
          Creates an agenda item on the selected meeting and attaches the current minutes PDF for council/board approval.
        </p>
        <form onSubmit={handleSendForApproval}>
          <div className="field gap-below">
            <label htmlFor="send-minutes-target">Target Agenda<RequiredMark /></label>
            {targetAgendas.length === 0 ? (
              <p className="muted small-text flush-top gap-below-sm">
                No other agendas found. Create a subsequent agenda first.
              </p>
            ) : (
              <select
                id="send-minutes-target"
                required
                value={targetAgendaId}
                onChange={(e) => setTargetAgendaId(e.target.value)}
              >
                {targetAgendas.map((a) => (
                  <option key={a.id} value={String(a.id)}>
                    {a.title}{a.meeting_date ? ` (${formatDateOnly(a.meeting_date)})` : ''}{a.status ? ` — ${a.status}` : ''}
                  </option>
                ))}
              </select>
            )}
          </div>
          <div className="field gap-below">
            <label htmlFor="send-minutes-section">Agenda Section</label>
            <input
              id="send-minutes-section"
              list="send-minutes-sections-list"
              value={sendSection}
              onChange={(e) => setSendSection(e.target.value)}
            />
            {sendSectionsList.length > 0 && (
              <datalist id="send-minutes-sections-list">
                {sendSectionsList.map((s) => <option key={s} value={s} />)}
              </datalist>
            )}
          </div>
          <Field label="Agenda Item Title" className="gap-below" required>
            <input
              id="send-minutes-title" value={sendTitle}
              onChange={(e) => setSendTitle(e.target.value)}
            />
          </Field>
          <div className="field gap-below">
            <label htmlFor="send-minutes-motion">Recommended Motion</label>
            <input
              id="send-minutes-motion"
              value={sendMotion}
              onChange={(e) => setSendMotion(e.target.value)}
            />
          </div>
          <div className="actions">
            <BusyButton type="submit" className="btn sm primary" busy={sendingApproval || !targetAgendaId}>
              {sendingApproval ? 'Sending…' : 'Add to Agenda'}
            </BusyButton>
            <CloseDialogButton className="btn sm" />
          </div>
          <FormError error={sendErr} fields={{ target_agenda_id: 'send-minutes-target', section: 'send-minutes-section', title: 'send-minutes-title', recommended_motion: 'send-minutes-motion' }} />
        </form>
      </div>
    </ModalDialog>
  );
}
