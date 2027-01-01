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
import type { FocusEvent } from 'react';
import { api, toTimeInputValue } from '../../../core/api.js';
import { announce } from '../../../core/announce.js';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import type { AppForm } from '../../../core/form.js';
import { useRentalWarning } from '../rentalWarning.js';
import type { Agenda, UpdateAgenda } from '../types.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

const savedDetails = (agenda: Agenda | null) => ({
  body: agenda?.body || '',
  meeting_date: agenda?.meeting_date || '',
  meeting_time: toTimeInputValue(agenda?.meeting_time),
  media_url: agenda?.media_url || '',
  media_type: agenda?.media_type || '',
  media_transcript: agenda?.media_transcript || '',
  media_captions_confirmed: Boolean(agenda?.media_captions_confirmed),
});

export type DetailsForm = AppForm<ReturnType<typeof savedDetails>>;

/** For two <Form>s of one form, which knows of one at a time: the one in use. The form itself says what is unsaved in both. */
export const sharedForm = (form: DetailsForm) => ({
  onFocus: (e: FocusEvent<HTMLFormElement>) => form.attach(e.currentTarget),
});

/** Where a message belongs: beside the board and date, or beside the recording. */
type Place = 'details' | 'recording';

/** The meeting details and the recording. They have a form each and save together: either sends whatever was changed. */
export default function useMeetingDetails(agendaId: number, agenda: Agenda | null, setAgenda: UpdateAgenda) {
  const [place, setPlace] = useState<Place>('details');
  const [message, setMessage] = useState('');
  const warnOfRental = useRentalWarning();
  const form = useAppForm({
    values: savedDetails(agenda),
    record: agendaId,
    within: `/app/agendas/${agendaId}`,
    send: async (values, { changes, opened }) => {
      if (!Object.keys(changes).length) {
        setMessage('No changes to save.');
        announce('No changes to save');
        return NOT_SENT;
      }
      setMessage('');
      const payload = { ...changes };
      if ('media_url' in changes || 'media_type' in changes) {
        payload.media_url = values.media_url.trim();
        payload.media_type = payload.media_url ? (values.media_type || 'video') : '';
        // A confirmation covers one recording, so always say what it is for this one.
        payload.media_captions_confirmed = values.media_captions_confirmed;
      }
      // The time box only takes "19:00", and the server knows the time as it is saved, such as "7:00 PM".
      const meeting_time = opened.meeting_time === toTimeInputValue(agenda?.meeting_time) ? agenda?.meeting_time : opened.meeting_time;
      return api<AgendaDetailOut>(`/api/agendas/${agendaId}`, { method: 'PATCH', body: JSON.stringify(payload), opened: { ...opened, meeting_time } });
    },
    done: (saved) => {
      setAgenda(saved);
      warnOfRental(saved);
      setMessage('Saved.');
      announce('Meeting details saved');
    },
  });

  const say = (text: string, where: Place = 'details') => {
    form.setError(null);
    setPlace(where);
    setMessage(text);
  };
  const fail = (error: unknown, where: Place = 'details') => {
    setPlace(where);
    setMessage('');
    form.setError(error);
  };

  /** The form of one place, which shows only the error of its own button. Give its <Form> `sharedForm` too. */
  const formAt = (where: Place): DetailsForm => ({
    ...form,
    error: place === where ? form.error : null,
    submit: (e) => {
      setPlace(where);
      return form.submit(e);
    },
  });
  const messageAt = (where: Place) => (place === where && !form.error ? message : '');

  const changeCaptions = async (options: { method: string; body?: BodyInit }, done: string) => {
    say('', 'recording');
    try {
      setAgenda(await api<AgendaDetailOut>(`/api/agendas/${agendaId}/captions`, options));
      announce(done);
      say(`${done}.`, 'recording');
    } catch (err) {
      fail(err, 'recording');
    }
  };

  return {
    details: { form: formAt('details'), message: messageAt('details') },
    recording: { form: formAt('recording'), message: messageAt('recording'), changeCaptions },
    say,
    fail,
  };
}
