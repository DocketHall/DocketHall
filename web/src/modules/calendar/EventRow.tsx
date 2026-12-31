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

import { api, formatTime, formatDateOnly } from '../../core/api.js';
import Tag from '../../core/Tag.jsx';
import { announce } from '../../core/announce.js';
import { holdFocus } from '../../core/holdFocus.js';
import { refresh } from '../../core/loaded.js';
import RowActions from '../../core/RowActions.jsx';
import type { CalendarEvent } from './types.js';

export default function EventRow({ ev, editingEvId, openEvent, closeEvent }: {
  ev: CalendarEvent;
  editingEvId: number | undefined;
  openEvent: (ev: CalendarEvent) => void;
  closeEvent: () => void;
}) {
  return (
    <tr>
      <td>{formatDateOnly(ev.event_date)}</td>
      <td><strong>{ev.title}</strong></td>
      <td><Tag>{ev.category}</Tag></td>
      <td className="muted">{[[ev.start_time, ev.end_time].filter(Boolean).map(formatTime).join('–'), ev.location].filter(Boolean).join(' · ') || '—'}</td>
      <td><Tag tone={ev.is_public ? 'ok' : 'warn'}>{ev.is_public ? 'Public' : 'Internal'}</Tag></td>
      <td>
        <RowActions label={`More actions for event ${ev.title}`} focusGroup="event-remove">
          <button
            type="button"
            className="btn sm"
            aria-label={`Edit event ${ev.title}`}
            data-focus-key={`event-edit-${ev.id}`}
            onClick={() => openEvent(ev)}
          >
            Edit
          </button>
          <button
            type="button"
            className="btn sm danger"
            aria-label={`Delete event ${ev.title}`}
            data-focus-group="event-remove"
            onClick={async (e) => {
              const restore = holdFocus(e.currentTarget);
              await api(`/api/calendar/events/${ev.id}`, { method: 'DELETE' });
              if (editingEvId === ev.id) closeEvent();
              await refresh('/api/calendar');
              announce(`Removed ${ev.title}`);
              restore();
            }}
          >
            Delete
          </button>
        </RowActions>
      </td>
    </tr>
  );
}
