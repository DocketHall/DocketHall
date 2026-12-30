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
import Tag from '../../../core/Tag.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import type { FormEvent } from 'react';
import type { FieldValues } from '../../../core/formFields.js';
import type { Agenda, FormMessage } from '../types.js';
import MinutesTools from './MinutesTools.jsx';
import { everyonePresent } from '../rollCall.js';
import type useAutosave from './useAutosave.js';
import type useMinutesPdf from './useMinutesPdf.js';
import type useOrdinanceHistory from './useOrdinanceHistory.js';
import type useSendForApproval from './useSendForApproval.js';

interface AttendanceCardProps {
  agenda: Agenda;
  values: Pick<Agenda, 'minutes_attendance' | 'minutes_notes'>;
  setValues: (patch: FieldValues) => void;
  msg: FormMessage;
  savingMeta: boolean;
  generating: boolean;
  handleMetaSave: (e: FormEvent) => void;
  handleGenerateDraft: () => void;
  onBlur: ReturnType<typeof useAutosave>['onBlur'];
  setStatus: (status: string) => void;
  /** The names on the roster of the board. */
  members: string[];
  approval: ReturnType<typeof useSendForApproval>;
  history: ReturnType<typeof useOrdinanceHistory>;
  pdf: ReturnType<typeof useMinutesPdf>;
  onNavigate?: (hash: string) => void;
}

/** Attendance, general notes and approval, with the actions on the whole minutes. */
export default function AttendanceCard({
  agenda, values, setValues, msg, savingMeta, generating, handleMetaSave, handleGenerateDraft, onBlur, setStatus, members,
  approval, history, pdf, onNavigate,
}: AttendanceCardProps) {
  const approved = agenda.minutes_status === 'approved';
  const { openSendForApprovalModal, sentTargetInfo } = approval;
  return (
    <div className="card">
      <div className="between gap-below">
        <h2 className="flush">Meeting Attendance &amp; Summary</h2>
        <div className="cluster-center">
          {agenda.has_uploaded_minutes && (
            <Tag tone="ok" title={`Serving uploaded minutes PDF: ${agenda.uploaded_minutes_name || 'minutes.pdf'}`}>
              Pre-Made Minutes PDF
            </Tag>
          )}
          <Tag tone={agenda.minutes_status === 'approved' ? 'ok' : 'warn'}>
            {agenda.minutes_status === 'approved' ? 'Approved Minutes' : 'Draft'}
          </Tag>
        </div>
      </div>
      <form onSubmit={handleMetaSave} onBlur={onBlur}>
        {!approved && <p className="muted small-text flush-top">Draft minutes save as you go. Only staff and council members can see them.</p>}
        <div className="field gap-below">
          <label htmlFor="minutes-attendance">Attendance / Roll Call</label>
          {members.length > 0 && !values.minutes_attendance.trim() && (
            <div className="gap-below-sm">
              <button type="button" className="btn sm" onClick={() => setValues({ minutes_attendance: everyonePresent(members) })}>Everyone Present</button>
              <span className="muted small-text gap-left">Then move anyone who was away to &ldquo;Absent&rdquo;.</span>
            </div>
          )}
          <textarea id="minutes-attendance" rows={2} placeholder="Present: Mayor, Councilmembers... Absent: ..." value={values.minutes_attendance} onChange={(e) => setValues({ minutes_attendance: e.target.value })} />
        </div>
        <div className="field gap-below">
          <label htmlFor="minutes-notes">General Meeting Notes / Call to Order &amp; Adjournment</label>
          <textarea id="minutes-notes" rows={2} placeholder="Called to order at 6:30 PM; adjourned at 8:15 PM." value={values.minutes_notes} onChange={(e) => setValues({ minutes_notes: e.target.value })} />
        </div>
        <div className="actions">
          <BusyButton type="submit" className="btn sm primary" busy={savingMeta}>Save Attendance &amp; Notes</BusyButton>
          <BusyButton type="button" className="btn sm" onClick={handleGenerateDraft} busy={generating}>
            {generating ? 'Generating…' : 'Auto-Generate Draft Minutes'}
          </BusyButton>
          <button type="button" className="btn sm" onClick={openSendForApprovalModal}>
            Send to Agenda for Approval
          </button>
          {approved
            ? <BusyButton type="button" className="btn sm" busy={savingMeta} onClick={() => setStatus('draft')}>Back to Draft</BusyButton>
            : <BusyButton type="button" className="btn sm" busy={savingMeta} onClick={() => setStatus('approved')}>Approve Minutes</BusyButton>}
          {msg.text && !msg.isError && (
            <span className="ok-msg flush">
              {msg.text}
              {sentTargetInfo?.target_agenda_id && (
                <>
                  {' '}
                  <button
                    type="button"
                    className="link-btn small-text strong"
                    onClick={() => {
                      if (onNavigate) onNavigate(`#agendas/${sentTargetInfo.target_agenda_id}`);
                      else window.location.href = `/app#agendas/${sentTargetInfo.target_agenda_id}`;
                    }}
                  >
                    Open Target Agenda &rarr;
                  </button>
                </>
              )}
            </span>
          )}
        </div>
        <MinutesTools agenda={agenda} history={history} pdf={pdf} />
        <FormError
          error={msg.isError ? (msg.error || msg.text) : null}
          takeFocus={!msg.byItself}
          fields={{ minutes_attendance: 'minutes-attendance', minutes_notes: 'minutes-notes' }}
        />
      </form>
    </div>
  );
}
