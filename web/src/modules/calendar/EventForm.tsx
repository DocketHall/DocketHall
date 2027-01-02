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

import { useWatch } from 'react-hook-form';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import EventTimeField from './EventTimeField.jsx';
import { api } from '../../core/api.js';
import { useAppForm } from '../../core/form.js';
import { changedFields, formPayload } from '../../core/formFields.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import { EMPTY_EVENT, NEW_EVENT } from './calendarEvents.js';
import type { CalendarEvent } from './types.js';
import type { CalendarEventOut } from '../../core/apiTypes/index.js';

/** Adds an event, or changes the one in `editing`. */
export default function EventForm({ editing, onClose }: { editing: CalendarEvent | null; onClose: () => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: { ...NEW_EVENT, ...formPayload(EMPTY_EVENT, editing ?? EMPTY_EVENT) },
    record: editing?.id,
    blankAfter: !editing,
    send: async (values, { opened }) => {
      const payload = formPayload(EMPTY_EVENT, values);
      const { repeats, repeats_until } = values;
      if (!editing) {
        return api<CalendarEventOut>('/api/calendar/events', { method: 'POST', body: JSON.stringify(repeats ? { ...payload, repeats, repeats_until } : payload) });
      }
      const changes = changedFields(payload, formPayload(EMPTY_EVENT, opened));
      if (!Object.keys(changes).length) return null;
      return api<CalendarEventOut>(`/api/calendar/events/${editing.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened: editing });
    },
    done: async (saved) => {
      const added = saved?.how_many_added ?? 1;
      showToast(editing ? 'Calendar event updated' : added > 1 ? `${added} calendar events added` : 'Calendar event added', 'ok');
      if (saved?.rental_warning) {
        showToast(`Saved, but ${saved.rental_warning}. Contact the renter or move the event.`, 'error');
      }
      onClose();
      await refresh('/api/calendar');
    },
  });
  const [start, end, repeats] = useWatch({ control: form.control, name: ['start_time', 'end_time', 'repeats'] });
  return (
    <Form of={form} className="stack gap-below">
      <div className="row">
        <Field label="Event Title" className="field-main" required>
          <input id="calendarmanagepage-event-title" placeholder="e.g. City Hall Closed — Thanksgiving" {...form.register('title')} />
        </Field>
        <Field label="Date" className="field-sm" required>
          <input id="calendarmanagepage-date" type="date" {...form.register('event_date')} />
        </Field>
        <div className="field field-sm">
          <label htmlFor="calendarmanagepage-category">Category</label>
          <select id="calendarmanagepage-category" {...form.register('category')}>
            <option value="Community Event">Community Event</option>
            <option value="Holiday / Closure">Holiday / Closure</option>
            <option value="Public Works">Public Works</option>
            <option value="Public Hearing">Public Hearing</option>
            <option value="Other">Other</option>
          </select>
        </div>
      </div>
      <div className="row">
        <EventTimeField id="calendarmanagepage-start-time" name="start_time" label="Start Time" value={start} onChange={(v) => form.set('start_time', v)} />
        <EventTimeField id="calendarmanagepage-end-time" name="end_time" label="End Time" value={end} onChange={(v) => form.set('end_time', v)} />
        <div className="field field-sm">
          <label htmlFor="calendarmanagepage-location">Location</label>
          <input id="calendarmanagepage-location" placeholder="e.g. Community Center" {...form.register('location')} />
        </div>
        <div className="field field-main">
          <label htmlFor="calendarmanagepage-notes-description">Notes / Description</label>
          <input id="calendarmanagepage-notes-description" {...form.register('description')} />
        </div>
      </div>
      {!editing && (
        <div className="row">
          <Field label="Repeats" className="field-sm" hint={repeats === 'monthly' ? 'On the same weekday, such as the second Tuesday.' : undefined}>
            <select {...form.register('repeats')}>
              <option value="">Does not repeat</option>
              <option value="weekly">Every week</option>
              <option value="two_weeks">Every two weeks</option>
              <option value="monthly">Every month</option>
              <option value="yearly">Every year</option>
            </select>
          </Field>
          {repeats && (
            <Field label="Repeats Until" className="field-sm" required>
              <input type="date" {...form.register('repeats_until')} />
            </Field>
          )}
        </div>
      )}
      <div className="actions">
        <label className="check-label">
          <input type="checkbox" {...form.register('is_public')} />
          Public Event
        </label>
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>{editing ? 'Save Event' : 'Add Calendar Event'}</BusyButton>
        {editing && (
          <button
            type="button"
            className="btn sm"
            onClick={onClose}
          >
            Cancel Edit
          </button>
        )}
      </div>
    </Form>
  );
}
