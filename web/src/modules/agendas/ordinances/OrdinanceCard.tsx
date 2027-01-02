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
import { formatDateOnly } from '../../../core/format.js';
import RowActions from '../../../core/RowActions.jsx';
import Tag from '../../../core/Tag.jsx';
import { useToast } from '../../../core/toast.jsx';
import NoticeDialog from './NoticeDialog.jsx';
import type { OrdinanceNotice } from './NoticeDialog.jsx';
import type { OrdinanceNoticeOut, OrdinanceOut, OrdinanceStepOut } from '../../../core/apiTypes/index.js';

function StepState({ step }: { step: OrdinanceStepOut }) {
  if (step.done_on) return <Tag tone="ok">Done {formatDateOnly(step.done_on)}</Tag>;
  if (step.late) return <Tag tone="danger">Was due {formatDateOnly(step.due_on)}</Tag>;
  return step.due_on ? <Tag tone="warn">By {formatDateOnly(step.due_on)}</Tag> : <Tag>To do</Tag>;
}

interface OrdinanceCardProps {
  ordinance: OrdinanceOut;
  onEdit: () => void;
  onDeleted: () => void;
  onNavigate: (hash: string) => void;
}

/** One ordinance: its steps, what does not fit together, and the meetings it was on. */
export default function OrdinanceCard({ ordinance, onEdit, onDeleted, onNavigate }: OrdinanceCardProps) {
  const { id, number, title, steps, problems, meetings, outcome } = ordinance;
  const showToast = useToast();
  const [notice, setNotice] = useState<OrdinanceNotice | null>(null);
  const [busy, setBusy] = useState('');
  const headingId = `ordinance-${id}`;

  const act = async (name: string, work: () => Promise<void>) => {
    setBusy(name);
    try {
      await work();
    } catch (err) {
      // api() rejects with an Error.
      showToast((err as Error).message, 'error');
    } finally {
      setBusy('');
    }
  };
  const openNotice = (kind: 'hearing' | 'adoption', heading: string) => act(kind, async () => {
    const { text } = await api<OrdinanceNoticeOut>(`/api/agendas/ordinances/${id}/notice?kind=${kind}`);
    setNotice({ heading: `${heading}: Ordinance ${number}`, text });
  });
  const remove = () => act('delete', async () => {
    await api(`/api/agendas/ordinances/${id}`, { method: 'DELETE' });
    showToast(`Ordinance ${number} deleted`, 'ok');
    onDeleted();
  });

  return (
    <article className="card stack" aria-labelledby={headingId}>
      <div className="between wraps-head">
        <h2 id={headingId} className="card-title">Ordinance {number}: {title}</h2>
        <RowActions label={`More actions for ordinance ${number}`}>
          <button type="button" className="btn sm" aria-label={`Edit ordinance ${number}`} onClick={onEdit}>Edit</button>
          {ordinance.hearing_on && (
            <BusyButton type="button" className="btn sm" aria-label={`Hearing Notice for ordinance ${number}`} busy={busy === 'hearing'} onClick={() => void openNotice('hearing', 'Hearing Notice')}>Hearing Notice</BusyButton>
          )}
          {ordinance.adopted_on && (
            <BusyButton type="button" className="btn sm" aria-label={`Publication Notice for ordinance ${number}`} busy={busy === 'adoption'} onClick={() => void openNotice('adoption', 'Publication Notice')}>Publication Notice</BusyButton>
          )}
          <BusyButton type="button" className="btn sm danger" aria-label={`Delete ordinance ${number}`} busy={busy === 'delete'} onClick={() => void remove()}>Delete</BusyButton>
        </RowActions>
      </div>
      {ordinance.code_section && <p className="muted flush">Changes {ordinance.code_section}</p>}
      {outcome && <p className="flush"><Tag>{outcome === 'withdrawn' ? 'Withdrawn' : 'Not adopted'}</Tag></p>}
      {problems.map((problem) => <p key={problem} className="notice warning flush">{problem}</p>)}
      {!outcome && (
        <ol className="stack" aria-label={`Steps for ordinance ${number}`}>
          {steps.map((step) => <li key={step.label}>{step.label} <StepState step={step} /></li>)}
        </ol>
      )}
      {meetings.length > 0 && (
        <ul aria-label={`Meetings about ordinance ${number}`}>
          {meetings.map((meeting) => (
            <li key={meeting.item_id}>
              <button type="button" className="link-btn" onClick={() => onNavigate(`#agendas/${meeting.agenda_id}`)}>{meeting.agenda_title}</button>
              {' '}{[formatDateOnly(meeting.meeting_date), meeting.minutes_action, meeting.minutes_vote].filter(Boolean).join(' · ')}
            </li>
          ))}
        </ul>
      )}
      {notice && <NoticeDialog notice={notice} onClose={() => setNotice(null)} />}
    </article>
  );
}
