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
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import Field from '../../../core/Field.jsx';
import { formatDateOnly } from '../../../core/format.js';
import { listOf } from '../../../core/loaded.js';
import LoadError from '../../../core/LoadError.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import PageHeader from '../../../core/PageHeader.jsx';
import { useToast } from '../../../core/toast.jsx';
import { useRows } from '../../../core/useApi.js';
import { useKeepFocus } from '../../../core/useKeepFocus.js';
import { counted } from '../../../core/words.js';
import type { PastMeetingsPublishedOut, PastMeetingWaitingOut } from '../../../core/apiTypes/index.js';

const AT_ONCE = 100; // the most that the server takes

interface MeetingRowProps {
  meeting: PastMeetingWaitingOut;
  ticked: boolean;
  busy: boolean;
  problem?: string;
  onTick: () => void;
  onNavigate: (hash: string) => void;
}

function MeetingRow({ meeting, ticked, busy, problem, onTick, onNavigate }: MeetingRowProps) {
  const name = `${meeting.body}, ${formatDateOnly(meeting.meeting_date)}, ${meeting.title}`;
  const files = [meeting.packet, meeting.minutes, meeting.attachments ? counted(meeting.attachments, 'attachment') : ''].filter(Boolean);
  return (
    <tr>
      <td><input type="checkbox" aria-label={`Publish ${name}`} checked={ticked} disabled={busy} onChange={onTick} /></td>
      <td>{formatDateOnly(meeting.meeting_date)}</td>
      <td>{meeting.body}</td>
      <td>
        <button type="button" className="link-btn" aria-label={`Open ${name}`} onClick={() => onNavigate(`#agendas/${meeting.id}`)}>{meeting.title}</button>
      </td>
      <td>{files.map((file) => <div key={file}>{file}</div>)}</td>
      <td>
        {problem && <div className="error-msg">{problem}</div>}
        {meeting.may_be_closed && <div className="box-warn box-pad-sm small-text">Looks like a closed meeting. Check that the public may see it.</div>}
        {meeting.may_list_people && <div className="box-warn box-pad-sm small-text">Has many phone numbers. Check it for a list of residents.</div>}
        {meeting.still_reading && <span className="muted">Its scans are still being read</span>}
      </td>
    </tr>
  );
}

/** Make many imported meetings public at once. Nobody is emailed about them. */
export default function PublishPastMeetingsPage({ onNavigate }: { onNavigate: (hash: string) => void }) {
  const showToast = useToast();
  const keepRef = useKeepFocus();
  const { data, error, reload } = useRows<PastMeetingWaitingOut>('/api/agendas/past-meetings/waiting', { fallback: 'The imported meetings could not be loaded.' });
  const [ticked, setTicked] = useState<number[]>([]);
  const [approve, setApprove] = useState(false);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [problems, setProblems] = useState<Record<number, string>>({});
  const meetings = listOf(data);
  // Without those that have been published or deleted since
  const chosen = meetings.filter((m) => ticked.includes(m.id)).map((m) => m.id);
  const clear = meetings.filter((m) => !m.may_be_closed && !m.may_list_people && !m.still_reading).slice(0, AT_ONCE).map((m) => m.id);
  const toggle = (id: number) => setTicked(chosen.includes(id) ? chosen.filter((other) => other !== id) : [...chosen, id]);

  const publish = async () => {
    setBusy(true);
    try {
      const { published, refused } = await api<PastMeetingsPublishedOut>('/api/agendas/past-meetings/publish', {
        method: 'POST', body: JSON.stringify({ agenda_ids: chosen, approve_minutes: approve, reason: reason.trim() }),
      });
      setProblems(Object.fromEntries(refused.map((r) => [r.id, r.problem])));
      showToast(`${counted(published, 'meeting')} published${refused.length ? `, ${refused.length} not published. The list says why.` : ''}`, refused.length ? 'error' : 'ok');
      await reload();
    } catch (err) {
      showToast((err as Error).message, 'error'); // what a failed request throws is an Error
    } finally {
      setBusy(false);
    }
  };

  return (
    <section ref={keepRef}>
      <PageHeader
        title="Publish Past Meetings"
        subtitle="Make imported meetings public, many at a time. Nobody is emailed."
        actions={<button type="button" className="btn sm" onClick={() => onNavigate('#agendas/past-meetings')}>Back to Import</button>}
      />
      {error && <div className="card"><LoadError message={error} onRetry={reload} /></div>}
      {!data && !error && <LoadingSkeleton variant="table" label="Loading imported meetings…" />}
      {data && !meetings.length && <div className="card"><EmptyState>No imported meetings are waiting to be published.</EmptyState></div>}
      {meetings.length > 0 && (
        <div className="card">
          <p className="flush-top">Open a meeting to check it. Select All leaves out meetings that look closed, those that may list residents, and those whose scans are still being read. Up to {AT_ONCE} are published at a time.</p>
          <div className="actions gap-below">
            <button type="button" className="btn sm" disabled={busy || !clear.length} onClick={() => setTicked(clear)}>Select All</button>
            <button type="button" className="btn sm" disabled={busy || !chosen.length} onClick={() => setTicked([])}>Clear Selection</button>
          </div>
          <div className="scroll-x" role="region" aria-label="Meetings to publish" tabIndex={0}>
            <DataTable aria-label="Meetings to publish">
              <thead><tr><th>Publish</th><th>Date</th><th>Board</th><th>Meeting</th><th>Files</th><th>Notes</th></tr></thead>
              <tbody>
                {meetings.map((m) => (
                  <MeetingRow key={m.id} meeting={m} ticked={chosen.includes(m.id)} busy={busy} problem={problems[m.id]} onTick={() => toggle(m.id)} onNavigate={onNavigate} />
                ))}
              </tbody>
            </DataTable>
          </div>
          <label className="check-option gap-above">
            <input type="checkbox" className="fit-width" checked={approve} disabled={busy} onChange={(e) => setApprove(e.target.checked)} />
            <span>Approve their minutes too, so that residents can read them</span>
          </label>
          <Field
            label="Reason for publishing files that fail the accessibility checks"
            hint="Only for an administrator, and only where the city refuses such files. At least 8 characters. Kept in the audit log."
          >
            <input id="publish-past-reason" maxLength={500} value={reason} disabled={busy} onChange={(e) => setReason(e.target.value)} />
          </Field>
          <div className="actions">
            <BusyButton type="button" className="btn primary" busy={busy} disabled={!chosen.length || chosen.length > AT_ONCE} onClick={publish}>
              Publish {counted(chosen.length, 'Meeting')}
            </BusyButton>
          </div>
        </div>
      )}
    </section>
  );
}
