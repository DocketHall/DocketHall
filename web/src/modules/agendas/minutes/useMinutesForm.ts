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


import { useRef, useState } from 'react';
import { api } from '../../../core/api.js';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { useSpokenMessage } from '../../../core/useSpokenMessage.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';
import { trimmed } from '../rollCall.js';
import type { Agenda, UpdateAgenda } from '../types.js';
import useAutosave from './useAutosave.js';

type Status = Agenda['minutes_status'];

const SAID: Record<string, string> = { approved: 'The minutes are approved.', draft: 'The minutes are a draft again.' };

/** The attendance and the notes, which save by themselves while the minutes are a draft, and the approval of the minutes. */
export default function useMinutesForm(agenda: Agenda, onAgendaUpdated?: UpdateAgenda) {
  // `target` is the agenda that the message is about, to open it.
  const [message, setMessage] = useState<{ text: string; isError: false; target?: number }>({ text: '', isError: false });
  useSpokenMessage(message);
  const [generating, setGenerating] = useState(false);
  /** What a press on Approve or Back to Draft sends along with what was typed. */
  const nextStatus = useRef<Status | null>(null);

  const form = useAppForm({
    values: { minutes_attendance: agenda.minutes_attendance || '', minutes_notes: agenda.minutes_notes || '' },
    record: agenda.id,
    send: async (_, { changes, opened }) => {
      const minutes_status = nextStatus.current;
      const fields = { ...changes, ...(minutes_status && { minutes_status }) };
      if (!Object.keys(fields).length) {
        setMessage({ text: 'No changes to save.', isError: false });
        return NOT_SENT;
      }
      setMessage({ text: '', isError: false });
      const updated = await api<AgendaDetailOut>(`/api/agendas/${agenda.id}`, { method: 'PATCH', body: JSON.stringify(trimmed(fields)), opened });
      return { updated, said: SAID[minutes_status || ''] || 'Saved.' };
    },
    done: ({ updated, said }) => {
      onAgendaUpdated?.(updated);
      setMessage({ text: said, isError: false });
    },
  });
  // What is approved changes only when somebody presses a button.
  const autosave = useAutosave(form, agenda.minutes_status !== 'approved');

  const say = (text: string, target?: number) => {
    form.setError(null);
    setMessage({ text, isError: false, target });
  };

  const setStatus = async (status: Status) => {
    nextStatus.current = status;
    await autosave.save();
    nextStatus.current = null;
  };

  const generateDraft = async () => {
    setGenerating(true);
    say('');
    try {
      // The draft is added to the saved notes, so save what was typed first.
      if (Object.keys(form.changes()).length && !await autosave.save()) return;
      onAgendaUpdated?.(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/generate-minutes-draft`, { method: 'POST' }));
      say('Draft minutes are ready. The minutes PDF prints each item’s motion and vote.');
    } catch (err) {
      autosave.fail(err);
    } finally {
      setGenerating(false);
    }
  };

  return { form, autosave, message, say, setStatus, generating, generateDraft };
}
