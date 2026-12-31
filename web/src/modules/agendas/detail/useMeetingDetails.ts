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

import { useState } from 'react';
import { api, toTimeInputValue } from '../../../core/api.js';
import { announce } from '../../../core/announce.js';
import { useRecordEdits } from '../../../core/recordForm.js';
import { useRentalWarning } from '../rentalWarning.js';
import type { FormEvent } from 'react';
import type { Agenda, FormMessage, UpdateAgenda } from '../types.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

function savedDetails(agenda: Agenda | null) {
  return {
    body: agenda?.body || '',
    meeting_date: agenda?.meeting_date || '',
    meeting_time: toTimeInputValue(agenda?.meeting_time),
    media_url: agenda?.media_url || '',
    media_type: agenda?.media_type || '',
    media_transcript: agenda?.media_transcript || '',
    media_captions_confirmed: Boolean(agenda?.media_captions_confirmed),
  };
}

/** The meeting details form: what has been typed, its save message and the caption actions. */
export default function useMeetingDetails(agendaId: number, agenda: Agenda | null, setAgenda: UpdateAgenda) {
  const { values: details, changed, opened: before, setValues: setDetails, markSaved } = useRecordEdits(agendaId, savedDetails(agenda), { within: `/app/agendas/${agendaId}` });
  // The time box only takes "19:00", and the server knows the time as it is saved, such as "7:00 PM".
  const opened = before.meeting_time === toTimeInputValue(agenda?.meeting_time) ? { ...before, meeting_time: agenda?.meeting_time } : before;
  const [saveMsg, setSaveMsg] = useState<FormMessage>({ text: '', isError: false, error: null });
  const warnOfRental = useRentalWarning();
  /** The meeting details and the recording save together: each form sends whatever was changed. */
  const saveDetails = async (e: FormEvent, recording: boolean, setBusy: (busy: boolean) => void) => {
    e.preventDefault();
    if (!Object.keys(changed).length) {
      setSaveMsg({ text: 'No changes to save.', isError: false, recording });
      announce('No changes to save');
      return;
    }
    const payload = { ...changed };
    if ('media_url' in changed || 'media_type' in changed) {
      payload.media_url = details.media_url.trim();
      payload.media_type = payload.media_url ? (details.media_type || 'video') : '';
      // A confirmation covers one recording, so always say what it is for this one.
      payload.media_captions_confirmed = details.media_captions_confirmed;
    }
    setSaveMsg({ text: '', isError: false });
    setBusy(true);
    try {
      const saved = await api<AgendaDetailOut>(`/api/agendas/${agendaId}`, { method: 'PATCH', body: JSON.stringify(payload), opened });
      setAgenda(saved);
      warnOfRental(saved);
      markSaved(changed);
      setSaveMsg({ text: 'Saved.', isError: false, recording });
      announce('Meeting details saved');
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setSaveMsg({ text: (err as Error).message, isError: true, error: err, recording });
    } finally {
      setBusy(false);
    }
  };
  const changeCaptions = async (options: { method: string; body?: BodyInit }, done: string) => {
    setSaveMsg({ text: '', isError: false });
    try {
      setAgenda(await api(`/api/agendas/${agendaId}/captions`, options));
      announce(done);
      setSaveMsg({ text: `${done}.`, isError: false, recording: true });
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setSaveMsg({ text: (err as Error).message, isError: true, error: err, recording: true });
    }
  };
  return { details, setDetails, saveDetails, saveMsg, setSaveMsg, changeCaptions };
}
