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

import { useCallback, useEffect, useState } from 'react';
import { api, toTimeInputValue } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { useRentalWarning } from '../rentalWarning.js';
import type { FormEvent } from 'react';
import type { MeetingTemplate, NextMeeting } from '../types.js';
import type { AgendaDetailOut, NextMeetingOut } from '../../../core/apiTypes/index.js';

/** What to start with: the items of the board's last meeting, nothing, or the number of a template. */
export const LAST = 'last';
export const BLANK = 'blank';

/** The New Agenda form: what the server suggests for the board, under what the person typed. */
export default function useNewAgenda(firstBody: string, templates: MeetingTemplate[], onCreated: (agendaId: number) => void) {
  const [body, setBody] = useState(firstBody);
  const [found, setFound] = useState<NextMeeting | null>(null);
  const [loadErr, setLoadErr] = useState('');
  const [typed, setTyped] = useState<{ title?: string; meeting_date?: string; meeting_time?: string }>({});
  const [picked, setPicked] = useState('');
  const [chosen, setChosen] = useState(() => new Set<number>());
  const [withMinutes, setWithMinutes] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const showToast = useToast();
  const warnOfRental = useRentalWarning();
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);

  useEffect(() => {
    let current = true;
    setFound(null);
    setLoadErr('');
    setErr(null);
    setPicked('');
    setWithMinutes(false);
    api<NextMeetingOut>(`/api/agendas/next-meeting?body=${encodeURIComponent(body)}`).then((next: NextMeeting) => {
      if (!current) return;
      setFound(next);
      setWithMinutes(Boolean(next.minutes));
      // The last meeting's own item about minutes gives way to the one for the minutes that wait now.
      setChosen(new Set(next.items.filter((i) => i.standing && !(next.minutes && /minutes/i.test(i.title))).map((i) => i.id)));
    }, (e: Error) => { if (current) setLoadErr(e.message || 'The last meeting could not be loaded.'); });
    return () => { current = false; };
  }, [body, attempt]);

  const source = picked || (found?.items.length ? LAST : BLANK);
  const template = templates.find((t) => String(t.id) === source);
  const fields = {
    title: found?.title || '',
    meeting_date: found?.meeting_date || '',
    ...typed,
    meeting_time: typed.meeting_time ?? toTimeInputValue(template?.meeting_time || found?.meeting_time || ''),
  };

  const pick = (next: string) => {
    setPicked(next);
    // A time that was cleared is not one that the person gave: the template sets it.
    if (typed.meeting_time === '') setTyped({ ...typed, meeting_time: undefined });
  };

  const toggle = (id: number) => setChosen((prev) => {
    const next = new Set(prev);
    if (!next.delete(id)) next.add(id);
    return next;
  });

  const create = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setErr(null);
    const agenda = { ...fields, title: fields.title.trim(), body };
    try {
      const made = source === LAST
        ? await api<AgendaDetailOut>('/api/agendas/next-meeting', { method: 'POST', body: JSON.stringify({ ...agenda, item_ids: [...chosen] }) })
        : await api<AgendaDetailOut>('/api/agendas', { method: 'POST', body: JSON.stringify({ ...agenda, template_id: template?.id ?? null }) });
      warnOfRental(made);
      if (withMinutes && found?.minutes) {
        try {
          await api(`/api/agendas/${found.minutes.id}/minutes/send-for-approval`, { method: 'POST', body: JSON.stringify({ target_agenda_id: made.id }) });
        } catch (minutesErr) {
          // What a failed request throws is an Error. The agenda itself is there.
          showToast(`The agenda was created, but the minutes were not added: ${(minutesErr as Error).message}`, 'error');
        }
      }
      onCreated(made.id);
    } catch (createErr) {
      setErr(createErr);
      setBusy(false);
    }
  };

  return {
    body, setBody, found, loadErr, retry, loading: !found && !loadErr, fields, setTyped, source, pick, chosen, toggle, withMinutes, setWithMinutes,
    busy, err, create,
  };
}
