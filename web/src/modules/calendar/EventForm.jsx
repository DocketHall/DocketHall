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

import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import EventTimeField from './EventTimeField.jsx';

export default function EventForm({ form, saveEvent, closeEvent }) {
  const { evForm, setEvForm, evErr, savingEv, editingEvId } = form;
  return (
    <form
      onSubmit={saveEvent}
      style={{ marginBottom: '1rem', display: 'grid', gap: '.65rem' }}
    >
      <div className="row">
        <div className="field" style={{ flex: 2, minWidth: 200 }}>
          <label htmlFor="calendarmanagepage-event-title">Event Title (required)</label>
          <input id="calendarmanagepage-event-title" required placeholder="e.g. City Hall Closed — Thanksgiving" value={evForm.title} onChange={(e) => { const { value } = e.target; setEvForm(f => ({ ...f, title: value })); }} />
        </div>
        <div className="field" style={{ minWidth: 150 }}>
          <label htmlFor="calendarmanagepage-date">Date (required)</label>
          <input id="calendarmanagepage-date" type="date" required value={evForm.event_date} onChange={(e) => { const { value } = e.target; setEvForm(f => ({ ...f, event_date: value })); }} />
        </div>
        <div className="field" style={{ minWidth: 160 }}>
          <label htmlFor="calendarmanagepage-category">Category</label>
          <select id="calendarmanagepage-category" value={evForm.category} onChange={(e) => { const { value } = e.target; setEvForm(f => ({ ...f, category: value })); }}>
            <option value="Community Event">Community Event</option>
            <option value="Holiday / Closure">Holiday / Closure</option>
            <option value="Public Works">Public Works</option>
            <option value="Public Hearing">Public Hearing</option>
            <option value="Other">Other</option>
          </select>
        </div>
      </div>
      <div className="row">
        <EventTimeField id="calendarmanagepage-start-time" label="Start Time" value={evForm.start_time} onChange={(v) => setEvForm(f => ({ ...f, start_time: v }))} />
        <EventTimeField id="calendarmanagepage-end-time" label="End Time" value={evForm.end_time} onChange={(v) => setEvForm(f => ({ ...f, end_time: v }))} />
        <div className="field" style={{ flex: 1, minWidth: 160 }}>
          <label htmlFor="calendarmanagepage-location">Location</label>
          <input id="calendarmanagepage-location" placeholder="e.g. Community Center" value={evForm.location} onChange={(e) => { const { value } = e.target; setEvForm(f => ({ ...f, location: value })); }} />
        </div>
        <div className="field" style={{ flex: 2, minWidth: 200 }}>
          <label htmlFor="calendarmanagepage-notes-description">Notes / Description</label>
          <input id="calendarmanagepage-notes-description" value={evForm.description} onChange={(e) => { const { value } = e.target; setEvForm(f => ({ ...f, description: value })); }} />
        </div>
      </div>
      <FormError error={evErr} fields={{ title: 'calendarmanagepage-event-title', event_date: 'calendarmanagepage-date', category: 'calendarmanagepage-category', start_time: 'calendarmanagepage-start-time', end_time: 'calendarmanagepage-end-time', location: 'calendarmanagepage-location', description: 'calendarmanagepage-notes-description' }} />
      <div className="actions" style={{ alignItems: 'center' }}>
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', marginRight: '.5rem' }}>
          <input type="checkbox" checked={!!evForm.is_public} onChange={(e) => { const { checked } = e.target; setEvForm(f => ({ ...f, is_public: checked })); }} />
          Public Event
        </label>
        <BusyButton type="submit" className="btn sm primary" busy={savingEv}>{editingEvId ? 'Save Event' : 'Add Calendar Event'}</BusyButton>
        {editingEvId && (
          <button
            type="button"
            className="btn sm"
            onClick={closeEvent}
          >
            Cancel Edit
          </button>
        )}
      </div>
    </form>
  );
}
