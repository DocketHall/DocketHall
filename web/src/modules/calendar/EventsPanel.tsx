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
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import Pagination, { type usePagination } from '../../core/Pagination.jsx';
import EventForm from './EventForm.jsx';
import EventRow from './EventRow.jsx';
import { useEditAddress } from '../../core/useEditAddress.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import type { CalendarEvent } from './types.js';

/** City events, holidays and closures: the form and the list. */
export default function EventsPanel({ events, eventsPg, loading, loadError }: {
  events: CalendarEvent[];
  eventsPg: ReturnType<typeof usePagination<CalendarEvent>>;
  loading: boolean;
  loadError: string;
}) {
  const [editing, setEditing] = useState<CalendarEvent | null>(null);
  const closeEvent = () => setEditing(null);
  const headingRef = useViewFocus(editing?.id);
  useEditAddress('event', { rows: events, editingId: editing?.id, open: setEditing, close: closeEvent });
  return (
    <div className="card">
      <h2 ref={headingRef} tabIndex={-1}>City Events, Holidays &amp; Closures</h2>
      <p className="muted">
        Finalized council/board meetings appear on the Public Calendar automatically. Add community events, holidays, or public works notices below.
      </p>
      <EventForm editing={editing} onClose={closeEvent} />

      {!events.length && (loading || loadError) ? (
        loading && <LoadingSkeleton variant="table" label="Loading events…" />
      ) : !events.length ? (
        <EmptyState>No custom calendar events added yet.</EmptyState>
      ) : (
        <>
        <div role="region" aria-label="City events and closures" tabIndex={0} className="scroll-x">
        <DataTable aria-label="City events and closures">
          <thead>
            <tr><th scope="col">Date</th><th scope="col">Title</th><th scope="col">Category</th><th scope="col">Time / Location</th><th scope="col">Visibility</th><th scope="col">Action</th></tr>
          </thead>
          <tbody>
                {eventsPg.pageItems.map((ev) => (
                  <EventRow key={ev.id} ev={ev} editingEvId={editing?.id} openEvent={setEditing} closeEvent={closeEvent} />
                ))}
          </tbody>
        </DataTable>
        </div>
        <Pagination
          page={eventsPg.page}
          totalPages={eventsPg.totalPages}
          totalItems={eventsPg.totalItems}
          pageSize={eventsPg.pageSize}
          onPageChange={eventsPg.setPage}
          onPageSizeChange={eventsPg.setPageSize}
        />
        </>
      )}
    </div>
  );
}
