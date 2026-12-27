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
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import type { FormEvent } from 'react';
import type { FieldValues } from '../../../core/formFields.js';
import type { Agenda, FormMessage } from '../types.js';
import type useMinutesPdf from './useMinutesPdf.js';
import type useOrdinanceHistory from './useOrdinanceHistory.js';
import type useSendForApproval from './useSendForApproval.js';
import { UPLOAD_TYPES } from '../../../core/uploadTypes.js';

interface AttendanceCardProps {
  agenda: Agenda;
  values: Pick<Agenda, 'minutes_attendance' | 'minutes_notes' | 'minutes_status'>;
  setValues: (patch: FieldValues) => void;
  msg: FormMessage;
  savingMeta: boolean;
  generating: boolean;
  handleMetaSave: (e: FormEvent) => void;
  handleGenerateDraft: () => void;
  approval: ReturnType<typeof useSendForApproval>;
  history: ReturnType<typeof useOrdinanceHistory>;
  pdf: ReturnType<typeof useMinutesPdf>;
  onNavigate?: (hash: string) => void;
}

/** Attendance, general notes and approval status, with the actions on the whole minutes. */
export default function AttendanceCard({
  agenda, values, setValues, msg, savingMeta, generating, handleMetaSave, handleGenerateDraft,
  approval, history, pdf, onNavigate,
}: AttendanceCardProps) {
  const { openSendForApprovalModal, sentTargetInfo } = approval;
  const { showOrdinances, toggleOrdinances } = history;
  const { uploadingMinutes, handleUploadMinutesPdf, handleRevertMinutesPdf } = pdf;
  return (
    <div className="card">
      <div className="between gap-below">
        <h2 className="flush">Meeting Attendance &amp; Summary</h2>
        <div className="cluster-center">
          {agenda.has_uploaded_minutes && (
            <span className="badge active" title={`Serving uploaded minutes PDF: ${agenda.uploaded_minutes_name || 'minutes.pdf'}`}>
              Pre-Made Minutes PDF
            </span>
          )}
          <span className={`badge ${agenda.minutes_status === 'approved' ? 'active' : 'draft'}`}>
            {agenda.minutes_status === 'approved' ? 'Approved Minutes' : 'Draft (PDF Watermarked)'}
          </span>
        </div>
      </div>
      <form onSubmit={handleMetaSave}>
        <div className="field gap-below excerpt">
          <label htmlFor="minutes-status">Minutes Approval Status</label>
          <select id="minutes-status" value={values.minutes_status} onChange={(e) => setValues({ minutes_status: e.target.value })}>
            <option value="draft">Draft (adds diagonal DRAFT watermark to PDF)</option>
            <option value="approved">Approved (final public minutes, no watermark)</option>
          </select>
        </div>
        <div className="field gap-below">
          <label htmlFor="minutes-attendance">Attendance / Roll Call</label>
          <textarea id="minutes-attendance" rows={2} placeholder="Present: Mayor, Councilmembers... Absent: ..." value={values.minutes_attendance} onChange={(e) => setValues({ minutes_attendance: e.target.value })} />
        </div>
        <div className="field gap-below">
          <label htmlFor="minutes-notes">General Meeting Notes / Call to Order &amp; Adjournment</label>
          <textarea id="minutes-notes" rows={2} placeholder="Called to order at 18:30; adjourned at 20:15." value={values.minutes_notes} onChange={(e) => setValues({ minutes_notes: e.target.value })} />
        </div>
        <div className="actions">
          <BusyButton type="submit" className="btn sm primary" busy={savingMeta}>Save Attendance &amp; Notes</BusyButton>
          <BusyButton type="button" className="btn sm" onClick={handleGenerateDraft} busy={generating}>
            {generating ? 'Generating…' : 'Auto-Generate Draft Minutes'}
          </BusyButton>
          <button type="button" className="btn sm" onClick={openSendForApprovalModal}>
            Send to Agenda for Approval
          </button>
          <button type="button" className="btn sm" aria-expanded={showOrdinances} onClick={toggleOrdinances}>
            {showOrdinances ? 'Hide Ordinance History' : 'Ordinance Passage History'}
          </button>
          <label className="btn sm" style={{ cursor: uploadingMinutes ? 'wait' : 'pointer', margin: 0 }}>
            {uploadingMinutes ? 'Uploading…' : (agenda.has_uploaded_minutes ? 'Replace Pre-Made Minutes PDF' : 'Upload Pre-Made Minutes PDF')}
            <input
              type="file"
              accept={UPLOAD_TYPES.pdf}
              className="sr-only"
              aria-disabled={uploadingMinutes || undefined}
              onClick={(e) => { if (uploadingMinutes) e.preventDefault(); }}
              onChange={async (e) => {
                const file = e.target.files?.[0];
                e.target.value = '';
                await handleUploadMinutesPdf(file);
              }}
            />
          </label>
          {agenda.has_uploaded_minutes && (
            <BusyButton
              type="button"
              className="btn sm danger"
              busy={uploadingMinutes}
              onClick={handleRevertMinutesPdf}
            >
              Revert to Generated Minutes ({agenda.uploaded_minutes_name || 'PDF'})
            </BusyButton>
          )}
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
        <FormError
          error={msg.isError ? (msg.error || msg.text) : null}
          fields={{ minutes_status: 'minutes-status', minutes_attendance: 'minutes-attendance', minutes_notes: 'minutes-notes' }}
        />
      </form>
    </div>
  );
}
