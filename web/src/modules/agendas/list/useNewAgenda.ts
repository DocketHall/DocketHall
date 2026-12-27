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
import { api } from '../../../core/api.js';
import { useRentalWarning } from '../rentalWarning.js';
import type { FormEvent } from 'react';

/** The New Agenda form's fields, kept while the person looks at other tabs. */
export default function useNewAgenda(onNavigate: (hash: string) => void) {
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [meetingDate, setMeetingDate] = useState('');
  const [meetingTime, setMeetingTime] = useState('');
  // A time or a governing body that the person gave is theirs: choosing a template leaves it alone.
  const [timeTyped, setTimeTyped] = useState(false);
  const [bodyChosen, setBodyChosen] = useState(false);
  const [templateId, setTemplateId] = useState('');
  const [formErr, setFormErr] = useState<Error | null>(null);
  const [creating, setCreating] = useState(false);
  const warnOfRental = useRentalWarning();

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (creating) return;
    setFormErr(null);
    setCreating(true);
    try {
      const created = await api('/api/agendas', {
        method: 'POST',
        body: JSON.stringify({
          title: title.trim(),
          body,
          meeting_date: meetingDate,
          meeting_time: meetingTime,
          template_id: templateId ? Number(templateId) : null,
        }),
      });
      setTitle('');
      setMeetingDate('');
      setTemplateId('');
      warnOfRental(created);
      onNavigate(`#agendas/${created.id}`);
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setFormErr(err as Error);
    } finally {
      setCreating(false);
    }
  };

  return {
    title, setTitle, body, setBody, meetingDate, setMeetingDate, meetingTime, setMeetingTime, timeTyped, setTimeTyped, bodyChosen, setBodyChosen,
    templateId, setTemplateId, formErr, creating, handleCreate,
  };
}
