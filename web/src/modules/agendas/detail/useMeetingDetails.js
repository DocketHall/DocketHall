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

function savedDetails(agenda) {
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
export default function useMeetingDetails(agendaId, agenda, setAgenda) {
  const { values: details, changed, setValues: setDetails, markSaved } = useRecordEdits(agendaId, savedDetails(agenda), { within: `/app/agendas/${agendaId}` });
  const [saveMsg, setSaveMsg] = useState(/** @type {import('../types.js').FormMessage} */ ({ text: '', isError: false, error: null }));
  const changeCaptions = async (options, done) => {
    setSaveMsg({ text: '', isError: false });
    try {
      setAgenda(await api(`/api/agendas/${agendaId}/captions`, options));
      announce(done);
      setSaveMsg({ text: `${done}.`, isError: false });
    } catch (err) {
      setSaveMsg({ text: err.message, isError: true, error: err });
    }
  };
  return { details, changed, setDetails, markSaved, saveMsg, setSaveMsg, changeCaptions };
}
