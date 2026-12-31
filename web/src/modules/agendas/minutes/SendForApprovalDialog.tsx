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
import { api, formatDateOnly } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import LoadError from '../../../core/LoadError.jsx';
import { listOf } from '../../../core/loaded.js';
import { useApi, useRows } from '../../../core/useApi.js';
import type { Agenda } from '../types.js';
import type { AgendaOut, AgendaPreferencesOut, MinutesForApprovalOut } from '../../../core/apiTypes/index.js';

const CONSENT = 'Consent Agenda';

/** The section to offer first, out of the city's own, if it has any. */
const sectionFor = (sections: string[]) => (
  !sections.length || sections.includes(CONSENT) ? CONSENT : sections.find((s) => /consent|minutes/i.test(s)) || sections[0]
);

interface SendForApprovalDialogProps {
  agenda: Agenda;
  onClose: () => void;
  onSent: (sent: MinutesForApprovalOut) => void;
}

/** Puts these minutes on a later agenda for approval. */
export default function SendForApprovalDialog({ agenda, onClose, onSent }: SendForApprovalDialogProps) {
  const agendas = useRows<AgendaOut>('/api/agendas', { fallback: 'Could not load target agendas' });
  const prefs = useApi<AgendaPreferencesOut>('/api/agendas/preferences');
  // Nothing can be added to a finalized agenda.
  const targets = listOf(agendas.data).filter((a) => a.id !== agenda.id && !a.finalized_at);
  const sections = listOf(prefs.data?.sections);
  const meeting = `${agenda.title}${agenda.meeting_date ? ` (${formatDateOnly(agenda.meeting_date)})` : ''}`;
  const form = useAppForm({
    values: {
      target_agenda_id: String(targets[0]?.id ?? ''),
      section: sectionFor(sections),
      title: `Approve Minutes — ${meeting}`,
      recommended_motion: `Approve the minutes of ${meeting} as presented.`,
    },
    send: ({ target_agenda_id, section, title, recommended_motion }) => (
      api<MinutesForApprovalOut>(`/api/agendas/${agenda.id}/minutes/send-for-approval`, {
        method: 'POST',
        body: JSON.stringify({
          target_agenda_id: Number(target_agenda_id),
          section: section.trim() || CONSENT,
          title: title.trim(),
          recommended_motion: recommended_motion.trim(),
        }),
      })
    ),
    done: (sent) => {
      onClose();
      onSent(sent);
    },
  });
  return (
    <ModalDialog className="modal-backdrop" ariaLabel="Send Minutes to Agenda for Approval" onClose={onClose} busy={form.busy}>
      <div className="modal-card modal-medium">
        <div className="between gap-below">
          <h2 className="card-title">Send Minutes to Agenda for Approval</h2>
          <CloseDialogButton className="btn sm">Close</CloseDialogButton>
        </div>
        <p className="muted flush-top small-text">
          Creates an agenda item on the selected meeting and attaches the current minutes PDF for council/board approval.
        </p>
        <Form of={form}>
          <div className="field gap-below">
            <label htmlFor="send-minutes-target">Target Agenda<RequiredMark /></label>
            {agendas.error ? (
              <LoadError message={agendas.error} onRetry={agendas.reload} />
            ) : !targets.length ? (
              <p className="muted small-text flush-top gap-below-sm">
                {agendas.data ? 'No other agendas found. Create a subsequent agenda first.' : 'Loading…'}
              </p>
            ) : (
              <select id="send-minutes-target" required {...form.register('target_agenda_id')}>
                {targets.map((a) => (
                  <option key={a.id} value={String(a.id)}>
                    {a.title}{a.meeting_date ? ` (${formatDateOnly(a.meeting_date)})` : ''}{a.status ? ` — ${a.status}` : ''}
                  </option>
                ))}
              </select>
            )}
          </div>
          <div className="field gap-below">
            <label htmlFor="send-minutes-section">Agenda Section</label>
            <input id="send-minutes-section" list="send-minutes-sections-list" {...form.register('section')} />
            {sections.length > 0 && (
              <datalist id="send-minutes-sections-list">
                {sections.map((s) => <option key={s} value={s} />)}
              </datalist>
            )}
          </div>
          <Field label="Agenda Item Title" className="gap-below" required>
            <input id="send-minutes-title" {...form.register('title')} />
          </Field>
          <div className="field gap-below">
            <label htmlFor="send-minutes-motion">Recommended Motion</label>
            <input id="send-minutes-motion" {...form.register('recommended_motion')} />
          </div>
          <div className="actions">
            <BusyButton type="submit" className="btn sm primary" busy={form.busy || !targets.length}>
              {form.busy ? 'Sending…' : 'Add to Agenda'}
            </BusyButton>
            <CloseDialogButton className="btn sm" />
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}
