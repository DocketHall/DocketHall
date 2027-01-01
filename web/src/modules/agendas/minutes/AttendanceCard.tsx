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
import { useWatch } from 'react-hook-form';
import Tag from '../../../core/Tag.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import type { Agenda } from '../types.js';
import MinutesTools from './MinutesTools.jsx';
import { everyonePresent } from '../rollCall.js';
import SendForApprovalDialog from './SendForApprovalDialog.jsx';
import type useMinutesForm from './useMinutesForm.js';
import useMinutesPdf from './useMinutesPdf.js';
import type useOrdinanceHistory from './useOrdinanceHistory.js';

interface AttendanceCardProps extends ReturnType<typeof useMinutesForm> {
  agenda: Agenda;
  /** The names on the roster of the board. */
  members: string[];
  history: ReturnType<typeof useOrdinanceHistory>;
  onNavigate?: (hash: string) => void;
}

/** Attendance, general notes and approval, with the actions on the whole minutes. */
export default function AttendanceCard({
  agenda, form, autosave, message, say, setStatus, generating, generateDraft, members, history, onNavigate,
}: AttendanceCardProps) {
  const approved = agenda.minutes_status === 'approved';
  const attendance = useWatch({ control: form.control, name: 'minutes_attendance' });
  const [sending, setSending] = useState(false);
  const pdf = useMinutesPdf({ agenda, say, fail: autosave.fail });
  const { target } = message;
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
      <Form of={form} takeFocus={!autosave.byItself} onSubmitCapture={autosave.onSubmitCapture} onBlur={autosave.onBlur}>
        {!approved && <p className="muted small-text flush-top">Draft minutes save as you go. Only staff and council members can see them.</p>}
        <div className="field gap-below">
          <label htmlFor="minutes-attendance">Attendance / Roll Call</label>
          {members.length > 0 && !attendance.trim() && (
            <div className="gap-below-sm">
              <button
                type="button"
                className="btn sm"
                onClick={() => {
                  form.set('minutes_attendance', everyonePresent(members));
                  document.getElementById('minutes-attendance')?.focus(); // this button goes, and the next thing is to move names
                }}
              >
                Everyone Present
              </button>
              <span className="muted small-text gap-left">Then move anyone who was away to &ldquo;Absent&rdquo;.</span>
            </div>
          )}
          <textarea id="minutes-attendance" rows={2} placeholder="Present: Mayor, Councilmembers... Absent: ..." {...form.register('minutes_attendance')} />
        </div>
        <div className="field gap-below">
          <label htmlFor="minutes-notes">General Meeting Notes / Call to Order &amp; Adjournment</label>
          <textarea id="minutes-notes" rows={2} placeholder="Called to order at 6:30 PM; adjourned at 8:15 PM." {...form.register('minutes_notes')} />
        </div>
        <div className="actions">
          <BusyButton type="submit" className="btn sm primary" busy={form.busy}>Save Attendance &amp; Notes</BusyButton>
          <BusyButton type="button" className="btn sm" onClick={generateDraft} busy={generating}>
            {generating ? 'Generating…' : 'Auto-Generate Draft Minutes'}
          </BusyButton>
          <button type="button" className="btn sm" onClick={() => { say(''); setSending(true); }}>
            Send to Agenda for Approval
          </button>
          {approved
            ? <BusyButton type="button" className="btn sm" busy={form.busy} onClick={() => setStatus('draft')}>Back to Draft</BusyButton>
            : <BusyButton type="button" className="btn sm" busy={form.busy} onClick={() => setStatus('approved')}>Approve Minutes</BusyButton>}
          {message.text && !form.error && (
            <span className="ok-msg flush">
              {message.text}
              {target && (
                <>
                  {' '}
                  <button
                    type="button"
                    className="link-btn small-text strong"
                    onClick={() => {
                      if (onNavigate) onNavigate(`#agendas/${target}`);
                      else window.location.href = `/app#agendas/${target}`;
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
      </Form>
      {sending && (
        <SendForApprovalDialog
          agenda={agenda}
          onClose={() => setSending(false)}
          onSent={(sent) => say(`Added "${sent.item_title}" to "${sent.target_agenda_title}".`, sent.target_agenda_id)}
        />
      )}
    </div>
  );
}
