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
import type { NextMeeting } from '../types.js';

/** What the next agenda of a board could start with, as the server suggests it and the person changes it. */
export default function useNextMeeting(firstBody: string, onStarted: (agendaId: number) => void) {
  const [body, setBody] = useState(firstBody);
  const [found, setFound] = useState<NextMeeting | null>(null);
  const [loadErr, setLoadErr] = useState('');
  const [fields, setFields] = useState({ title: '', meeting_date: '', meeting_time: '' });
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
    api(`/api/agendas/next-meeting?body=${encodeURIComponent(body)}`).then((next: NextMeeting) => {
      if (!current) return;
      setFound(next);
      if (!next.last) return;
      setFields({ title: next.title, meeting_date: next.meeting_date, meeting_time: toTimeInputValue(next.meeting_time) });
      setWithMinutes(Boolean(next.minutes));
      // The last meeting's own item about minutes gives way to the one for the minutes that wait now.
      setChosen(new Set(next.items.filter((i) => i.standing && !(next.minutes && /minutes/i.test(i.title))).map((i) => i.id)));
    }, (e: Error) => { if (current) setLoadErr(e.message || 'The last meeting could not be loaded.'); });
    return () => { current = false; };
  }, [body, attempt]);

  const toggle = (id: number) => setChosen((prev) => {
    const next = new Set(prev);
    if (!next.delete(id)) next.add(id);
    return next;
  });

  const start = async (e: FormEvent) => {
    e.preventDefault();
    if (busy || !found?.last) return;
    setBusy(true);
    setErr(null);
    try {
      const made = await api('/api/agendas/next-meeting', {
        method: 'POST',
        body: JSON.stringify({ ...fields, title: fields.title.trim(), body, item_ids: [...chosen], agenda_id: found.draft?.id ?? null }),
      });
      warnOfRental(made);
      if (withMinutes && found.minutes) {
        try {
          await api(`/api/agendas/${found.minutes.id}/minutes/send-for-approval`, { method: 'POST', body: JSON.stringify({ target_agenda_id: made.id }) });
        } catch (minutesErr) {
          // What a failed request throws is an Error. The agenda itself is there.
          showToast(`The agenda was started, but the minutes were not added: ${(minutesErr as Error).message}`, 'error');
        }
      }
      onStarted(made.id);
    } catch (startErr) {
      setErr(startErr);
      setBusy(false);
    }
  };

  return { body, setBody, found, loadErr, retry, fields, setFields, chosen, toggle, withMinutes, setWithMinutes, busy, err, start };
}
