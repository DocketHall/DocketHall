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

import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import Pagination, { type usePagination } from '../../core/Pagination.jsx';
import EventForm from './EventForm.jsx';
import EventRow from './EventRow.jsx';
import type { useEventEditor, useEventFormState } from './useEventEditor.js';
import type { CalendarEvent } from './types.js';

/** City events, holidays and closures: the form and the list. */
export default function EventsPanel({ form, editor, events, eventsPg, loading, loadError, loadAll }: {
  form: ReturnType<typeof useEventFormState>;
  editor: ReturnType<typeof useEventEditor>;
  events: CalendarEvent[];
  eventsPg: ReturnType<typeof usePagination> & { pageItems: CalendarEvent[] };
  loading: boolean;
  loadError: string;
  loadAll: () => Promise<void>;
}) {
  const { eventsHeadingRef, editingEvId } = form;
  const { openEvent, closeEvent, saveEvent } = editor;
  return (
    <div className="card">
      <h2 ref={eventsHeadingRef} tabIndex={-1}>City Events, Holidays &amp; Closures</h2>
      <p className="muted">
        Finalized council/board meetings appear on the Public Calendar automatically. Add community events, holidays, or public works notices below.
      </p>
      <EventForm form={form} saveEvent={saveEvent} closeEvent={closeEvent} />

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
                  <EventRow key={ev.id} ev={ev} editingEvId={editingEvId} openEvent={openEvent} closeEvent={closeEvent} loadAll={loadAll} />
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
