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
import { useConfirmDialog } from '../../../core/ConfirmDialog.jsx';
import { api, formatDateOnly, todayIso } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { withTold } from '../../../core/mailStatus.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { useRowDraft } from '../../../core/useRowDraft.js';
import { useUnsavedChanges } from '../../../core/unsavedChanges.js';
import RowActions from '../../../core/RowActions.jsx';
import { isAgendaFinalized } from '../backlog/agendaRules.js';
import { meetingChoice } from '../council/proposalFields.js';
import SubmissionFileLink from './SubmissionFileLink.jsx';
import type { AgendaCategory, AgendaSummary, Submission, SubmissionDoc } from '../types.js';
import type {
  SubmissionAcceptedOut,
  SubmissionDeclinedOut,
  SubmissionDocumentApprovedOut,
} from '../../../core/apiTypes/index.js';

/** The agenda a proposal is offered first: the requested one, else one on the requested date, else the next meeting. */
function defaultAssignment(sub: Submission, targetOptions: AgendaSummary[]) {
  // The requested agenda may have been finalized since; then it is no longer in the list.
  if (targetOptions.some(a => a.id === sub.target_agenda_id)) return String(sub.target_agenda_id);
  const dated = sub.target_date ? targetOptions.find(a => a.meeting_date === sub.target_date) : null;
  if (dated) return String(dated.id);
  const today = todayIso();
  const coming = targetOptions.filter(a => a.meeting_date && a.meeting_date >= today);
  const next = coming.reduce<AgendaSummary | undefined>((best, a) => (best && best.meeting_date! <= a.meeting_date! ? best : a), undefined);
  const offered = next || targetOptions[0];
  return offered ? String(offered.id) : '__new__';
}

/** What the submitter asked for, in words. */
function requestedText(sub: Submission) {
  if (sub.target_agenda_title) {
    return sub.target_agenda_date ? `${sub.target_agenda_title} (${formatDateOnly(sub.target_agenda_date)})` : sub.target_agenda_title;
  }
  const wishes = [formatDateOnly(sub.target_date), sub.target_note].filter(Boolean);
  return wishes.length ? wishes.join(' · ') : 'Any upcoming agenda';
}

/** Where an accepted proposal went. */
function acceptedText(sub: Submission) {
  if (sub.item_removed) return 'The agenda item was removed. Decline the files that wait for approval.';
  if (!sub.accepted_agenda_title) return 'In the backlog';
  return `On ${sub.accepted_agenda_title}${sub.accepted_agenda_date ? ` (${formatDateOnly(sub.accepted_agenda_date)})` : ''}`;
}

const NEW_TITLE = 'Regular Meeting';

/** The meeting that is made for this proposal. */
function NewAgendaFields({ sub, title, setTitle, date }: {
  sub: Submission; title: string; setTitle: (title: string) => void; date: ReturnType<typeof useRowDraft<string>>;
}) {
  useUnsavedChanges(title !== NEW_TITLE || date.changed);
  return (
    <div className="gap-above-sm stack-sm">
      <label className="labelled-field">
        <span>New agenda title</span>
        <input name="new_agenda_title" aria-label={`New agenda title for ${sub.title}`} placeholder="New agenda title" value={title} onChange={(e) => setTitle(e.target.value)} />
      </label>
      <label className="labelled-field">
        <span>Meeting date</span>
        <input id={`new-agenda-date-${sub.id}`} name="new_agenda_date" aria-label={`Meeting date of the new agenda for ${sub.title}`} type="date" value={date.value} onChange={(e) => date.set(e.target.value)} />
      </label>
    </div>
  );
}

interface SubmissionRowProps {
  sub: Submission;
  agendas: AgendaSummary[];
  proposalBodies: string[];
  categories?: AgendaCategory[];
}

export default function SubmissionRow({ sub, agendas, proposalBodies, categories = [] }: SubmissionRowProps) {
  const showToast = useToast();
  const { askConfirm, confirmDialog } = useConfirmDialog();
  const editableAgendas = agendas.filter(a => !isAgendaFinalized(a, categories));
  const takingProposals = editableAgendas.filter(a => proposalBodies.includes(a.body));
  const targetOptions = takingProposals.length ? takingProposals : editableAgendas;

  const defaultSel = defaultAssignment(sub, targetOptions);

  const [chosenAgenda, setSelAgenda] = useState(defaultSel);
  const selAgenda = chosenAgenda === '__new__' || targetOptions.some(a => String(a.id) === chosenAgenda) ? chosenAgenda : defaultSel;
  const [newTitle, setNewTitle] = useState(NEW_TITLE);
  const newDate = useRowDraft(sub.target_date || '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  /** Accept or decline removes the pressed button (often the whole row). */
  const runSubmission = async (action: () => Promise<void>) => {
    const restore = holdFocus();
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setError(err as Error);
    } finally {
      setBusy(false);
      restore();
    }
  };

  const subDocs: SubmissionDoc[] = Array.isArray(sub.documents) ? sub.documents : [];
  const meta = [
    sub.section,
    sub.description,
    sub.recommended_motion && `Motion: ${sub.recommended_motion}`,
    sub.fiscal_impact && `Fiscal: ${sub.fiscal_impact}`,
  ].filter(Boolean);

  const targetText = requestedText(sub);
  const dayIsMissing = sub.target_date && !sub.target_agenda_id && !editableAgendas.some(a => a.meeting_date === sub.target_date);

  return (
    <tr>
      <td>
        <div className="strong">{sub.title}</div>
        {meta.length > 0 && <div className="muted small-text">{meta.join(' · ')}</div>}
        {subDocs.length > 0 && (
          <ul className="indented-list small-text" aria-label={`Attachments for ${sub.title}`}>
            {subDocs.map(d => (
              <li key={d.id}>
                <SubmissionFileLink submissionId={sub.id} file={d} />
                {d.approval_status === 'pending' && ' (pending approval)'}
              </li>
            ))}
          </ul>
        )}
      </td>
      <td className="muted">{sub.submitted_name || sub.submitted_username || '—'}</td>
      <td className="muted">{targetText}</td>
      <td>
        {sub.status === 'accepted' ? (
          <span className="muted">
            {acceptedText(sub)}
          </span>
        ) : (
          <>
            <select aria-label={`Assign agenda for ${sub.title}`} className="min-lg max-lg" value={selAgenda} onChange={(e) => setSelAgenda(e.target.value)}>
              {targetOptions.map(a => (
                <option key={a.id} value={a.id}>{meetingChoice(a)}</option>
              ))}
              <option value="__new__">+ Create new agenda…</option>
            </select>
            {dayIsMissing && selAgenda !== '__new__' && (
              <div className="muted small-text">There is no open agenda for {formatDateOnly(sub.target_date)}.</div>
            )}
            {selAgenda === '__new__' && <NewAgendaFields sub={sub} title={newTitle} setTitle={setNewTitle} date={newDate} />}
          </>
        )}
        <FormError error={error} fields={{ new_agenda_date: `new-agenda-date-${sub.id}` }} />
      </td>
      <td>
        <RowActions label={`More actions for proposal ${sub.title}`} focusGroup="submission-action">
          {sub.status === 'accepted' ? (
            subDocs.filter(d => d.approval_status === 'pending').map(d => (
              <React.Fragment key={d.id}>
                {!sub.item_removed && (
                  <BusyButton
                    type="button"
                    className="btn sm primary"
                    busy={busy}
                    data-focus-group="submission-action"
                    onClick={() => runSubmission(async () => {
                      const answer = await api<SubmissionDocumentApprovedOut>(`/api/agendas/council/submissions/${sub.id}/documents/${d.id}/approve`, { method: 'POST' });
                      showToast(withTold(`Approved "${d.filename}"`, answer), 'ok');
                      await refresh('/api/agendas');
                    })}
                  >
                    Approve {d.filename}
                  </BusyButton>
                )}
                <BusyButton
                  type="button"
                  className="btn sm danger"
                  busy={busy}
                  data-focus-group="submission-decline"
                  onClick={() => runSubmission(async () => {
                    const reason = await askConfirm({
                      title: `Decline the attachment "${d.filename}"?`,
                      message: 'The person who proposed it is emailed. This cannot be undone. It is not added to the agenda item.',
                      promptLabel: 'Reason (optional, sent with the email)',
                      confirmLabel: 'Decline',
                      danger: true,
                    });
                    if (reason === null) return;
                    const answer = await api<SubmissionDeclinedOut>(`/api/agendas/council/submissions/${sub.id}/documents/${d.id}/decline`, {
                      method: 'POST',
                      body: JSON.stringify({ review_note: reason.trim() }),
                    });
                    showToast(withTold(`Declined "${d.filename}"`, answer), 'ok');
                    await refresh('/api/agendas');
                  })}
                >
                  Decline {d.filename}
                </BusyButton>
              </React.Fragment>
            ))
          ) : (
            <>
              <BusyButton
                type="button"
                className="btn sm primary"
                aria-label={`Accept & Add: ${sub.title}`}
                busy={busy}
                data-focus-group="submission-action"
                onClick={() => runSubmission(async () => {
                  const payload = selAgenda === '__new__'
                    ? { new_agenda_title: newTitle.trim(), new_agenda_date: newDate.value || null }
                    : { agenda_id: Number(selAgenda) };
                  const answer = await api<SubmissionAcceptedOut>(`/api/agendas/council/submissions/${sub.id}/accept`, {
                    method: 'POST',
                    body: JSON.stringify(payload),
                  });
                  showToast(withTold(`Added "${sub.title}" to agenda`, answer), 'ok');
                  await refresh('/api/agendas');
                })}
              >
                Accept &amp; Add
              </BusyButton>
              <BusyButton
                type="button"
                className="btn sm danger"
                aria-label={`Decline ${sub.title}`}
                busy={busy}
                data-focus-group="submission-decline"
                onClick={() => runSubmission(async () => {
                  const reason = await askConfirm({
                    title: `Decline the proposal "${sub.title}"?`,
                    message: 'The person who proposed it is emailed. This cannot be undone. They would have to send in a new proposal.',
                    promptLabel: 'Reason, sent with the email',
                    promptRequired: true,
                    confirmLabel: 'Decline',
                    danger: true,
                  });
                  if (reason === null) return;
                  const answer = await api<SubmissionDeclinedOut>(`/api/agendas/council/submissions/${sub.id}/decline`, {
                    method: 'POST',
                    body: JSON.stringify({ review_note: reason.trim() }),
                  });
                  showToast(withTold(`Declined "${sub.title}"`, answer), 'ok');
                  await refresh('/api/agendas');
                })}
              >
                Decline
              </BusyButton>
            </>
          )}
        </RowActions>
        {confirmDialog}
      </td>
    </tr>
  );
}
