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
import type { ShowToast } from '../../core/toast.jsx';
import { api } from '../../core/api.js';
import { changedFields, formPayload } from '../../core/formFields.js';
import { refresh } from '../../core/loaded.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { EMPTY_EVENT } from './calendarEvents.js';
import type { FormEvent } from 'react';
import type { CalendarEvent } from './types.js';
import type { CalendarEventOut } from '../../core/apiTypes/index.js';

/** The event form: which event it holds and its values. */
export function useEventFormState() {
  const [editingEvId, setEditingEvId] = useState<number | null>(null);
  const [savingEv, setSavingEv] = useState(false);
  // The event as it was opened, so that saving sends only what was changed.
  const openedEventRef = useRef<CalendarEvent | null>(null);
  const [evForm, setEvForm] = useState(EMPTY_EVENT);
  const [evErr, setEvErr] = useState<unknown>(null);
  const eventsHeadingRef = useViewFocus(editingEvId);
  return {
    editingEvId, setEditingEvId, savingEv, setSavingEv, openedEventRef, evForm, setEvForm, evErr, setEvErr,
    eventsHeadingRef,
  };
}

/** Opening (also from the address), saving and closing the event form. */
export function useEventEditor({ form, events, showToast }: {
  form: ReturnType<typeof useEventFormState>;
  events: CalendarEvent[];
  showToast: ShowToast;
}) {
  const { editingEvId, setEditingEvId, savingEv, setSavingEv, openedEventRef, evForm, setEvForm, setEvErr } = form;

  function closeEvent() {
    openedEventRef.current = null;
    setEditingEvId(null);
    setEvForm(EMPTY_EVENT);
    setEvErr(null);
  }

  function openEvent(ev: CalendarEvent) {
    openedEventRef.current = ev;
    setEditingEvId(ev.id);
    setEvForm({ ...EMPTY_EVENT, ...formPayload(EMPTY_EVENT, ev) });
  }
  useEditAddress('event', { rows: events, editingId: editingEvId, open: openEvent, close: closeEvent });

  const saveEvent = async (e: FormEvent) => {
    e.preventDefault();
    if (savingEv) return;
    setSavingEv(true);
    setEvErr(null);
    try {
      const payload = formPayload(EMPTY_EVENT, evForm);
      let saved: { rental_warning?: string } | undefined;
      if (editingEvId) {
        const opened = openedEventRef.current!; // set by openEvent
        const changes = changedFields(payload, formPayload(EMPTY_EVENT, opened));
        if (Object.keys(changes).length) {
          saved = await api<CalendarEventOut>(`/api/calendar/events/${editingEvId}`, { method: 'PATCH', body: JSON.stringify(changes), opened });
        }
        showToast('Calendar event updated', 'ok');
      } else {
        saved = await api<CalendarEventOut>('/api/calendar/events', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Calendar event added', 'ok');
      }
      if (saved?.rental_warning) {
        showToast(`Saved, but ${saved.rental_warning}. Contact the renter or move the event.`, 'error');
      }
      closeEvent();
      await refresh('/api/calendar');
    } catch (err) {
      setEvErr(err);
    } finally {
      setSavingEv(false);
    }
  };

  return { openEvent, closeEvent, saveEvent };
}
