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

import { useNextMeeting } from './useNextMeeting.js';
import LoadError from '../../../core/LoadError.jsx';
import type { CalendarMeeting } from './useNextMeeting.js';
import React, { useState } from 'react';
import { formatDateOnly, formatTime } from '../../../core/api.js';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import DataTable from '../../../core/DataTable.jsx';
import Pagination from '../../../core/Pagination.jsx';
import AgendaRow from './AgendaRow.jsx';
import type { RefObject } from 'react';
import type { AgendaSummary } from '../types.js';
import type { usePagination } from '../../../core/Pagination.jsx';
import type { useAgendaList } from './useAgendaList.js';
import type { AgendaView } from './AgendaRow.jsx';
import { SEARCH_LENGTH } from '../../../core/searchWords.js';

interface AgendaFiltersProps {
  list: ReturnType<typeof useAgendaList>;
  headingRef: RefObject<HTMLParagraphElement | null>;
}

function AgendaFilters({ list, headingRef: listHeadingRef }: AgendaFiltersProps) {
  const { bodyFilter, setBodyFilter, bodyOptions, yearFilter, setYearFilter, yearOptions, q, setQ } = list;

  return (
    <div className="between gap-below">
      <p ref={listHeadingRef} tabIndex={-1} className="muted flush">
        Published meeting agendas, packets, and approved minutes.
      </p>
      <div className="cluster-center shrinkable">
        <select aria-label="Filter by Board" value={bodyFilter} onChange={(e) => setBodyFilter(e.target.value)} className="fit-width">
          <option value="">All Boards</option>
          {bodyOptions.map((b) => <option key={b} value={b}>{b}</option>)}
        </select>
        <select aria-label="Filter by Year" value={yearFilter} onChange={(e) => setYearFilter(e.target.value)} className="fit-width">
          <option value="">All Years</option>
          {yearOptions.map((y) => <option key={y} value={y}>{y}</option>)}
        </select>
        <input
          maxLength={SEARCH_LENGTH}
          aria-label="Search meetings"
          className="excerpt"
          placeholder="Search meetings…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
      </div>
    </div>
  );
}

/** The meetings still to come, the next one first. */
function upcomingFirst(meetings: AgendaSummary[]) {
  const when = (a: AgendaSummary) => `${a.meeting_date} ${clockOf(a.meeting_time)}`;
  return meetings.filter((a) => a.upcoming).sort((a, b) => when(a).localeCompare(when(b)));
}

/** "6:30 PM" and "18:30" as 18:30, so that times of one day sort. Anything else sorts first. */
function clockOf(time: string | null | undefined) {
  const m = /^\s*(\d{1,2}):(\d{2})\s*([ap])?/i.exec(time || '');
  if (!m) return '';
  const hour = m[3] ? (Number(m[1]) % 12) + (m[3].toLowerCase() === 'p' ? 12 : 0) : Number(m[1]);
  return `${String(hour).padStart(2, '0')}:${m[2]}`;
}

function MeetingTable({ meetings, view, label }: { meetings: AgendaSummary[]; view: AgendaView; label: string }) {
  return (
    <div role="region" tabIndex={0} aria-label={label} className="scroll-x">
      <DataTable>
        <caption className="sr-only">{label}</caption>
        <thead>
          <tr><th scope="col">Meeting</th><th scope="col">Body</th><th scope="col">Date</th><th scope="col">Time</th><th scope="col">Items</th><th scope="col">Documents</th></tr>
        </thead>
        <tbody>
          {meetings.map((a) => <AgendaRow key={a.id} a={a} view={view} />)}
        </tbody>
      </DataTable>
    </div>
  );
}

/** The calendar's next meeting, when it comes before every published agenda. */
function useSoonerMeeting(published: string | null | undefined, unfiltered: boolean) {
  const onCalendar = useNextMeeting();
  // Only while nothing is filtered out: the calendar's meetings are not sorted by board.
  return unfiltered && onCalendar && (!published || onCalendar.event_date < published) ? onCalendar : null;
}

function CalendarNotice({ meeting }: { meeting: CalendarMeeting }) {
  return (
    <p>
      <strong>Next meeting on the city calendar:</strong> {meeting.title}, {formatDateOnly(meeting.event_date)}
      {meeting.start_time ? ` at ${formatTime(meeting.start_time)}` : ''}. Its agenda is not published yet.
    </p>
  );
}

interface AgendaListProps {
  list: ReturnType<typeof useAgendaList>;
  pg: ReturnType<typeof usePagination<AgendaSummary>>;
  view: AgendaView;
  headingRef: RefObject<HTMLParagraphElement | null>;
}

export default function AgendaList({ list, pg, view, headingRef }: AgendaListProps) {
  const { loading, loadErr, loadAgendas, filtered, q, bodyFilter, yearFilter } = list;
  const searching = Boolean(q || bodyFilter || yearFilter);
  const upcoming = upcomingFirst(filtered);
  const next = upcoming.find((a) => !a.cancelled_at);
  const sooner = useSoonerMeeting(next?.meeting_date, !searching);
  // Past meetings stay closed until asked for, unless they are all there is or somebody is looking for one.
  const [asked, setAsked] = useState<boolean | null>(null);
  const showPast = asked ?? (!upcoming.length || searching);
  const pastCount = pg.totalItems;

  return (
    <>
      <AgendaFilters list={list} headingRef={headingRef} />
      {loading ? (
        <LoadingSkeleton variant="table" label="Loading agendas…" />
      ) : loadErr ? (
        <LoadError message={loadErr} onRetry={loadAgendas} />
      ) : !filtered.length ? (
        <EmptyState role="status">
          {searching ? 'No published agendas match your search.' : 'No agendas are published yet.'}
        </EmptyState>
      ) : (
        <>
          <p className="field-hint" aria-hidden="true">Links marked ↗ open in a new tab.</p>
          {sooner && <CalendarNotice meeting={sooner} />}
          {upcoming.length > 0 && (
            <section aria-labelledby="upcoming-meetings">
              <h2 id="upcoming-meetings" className="panel-title">Upcoming meetings</h2>
              {next && (
                <p>
                  <strong>{sooner ? 'Next published agenda:' : 'Next meeting:'}</strong> {next.title}, {formatDateOnly(next.meeting_date)}
                  {next.meeting_time ? ` at ${formatTime(next.meeting_time)}` : ''}
                </p>
              )}
              <MeetingTable meetings={upcoming} view={view} label="Upcoming meeting agendas" />
            </section>
          )}
          {pastCount > 0 && (
            <section aria-labelledby="past-meetings">
              <h2 id="past-meetings" className="panel-title">Past meetings</h2>
              <button type="button" className="btn sm" aria-expanded={showPast} onClick={() => setAsked(!showPast)}>
                {showPast ? 'Hide past meetings' : `Show past meetings (${pastCount})`}
              </button>
              {showPast && (
                <>
                  <MeetingTable meetings={pg.pageItems} view={view} label="Past meeting agendas and minutes" />
                  <Pagination
                    page={pg.page}
                    totalPages={pg.totalPages}
                    totalItems={pg.totalItems}
                    pageSize={pg.pageSize}
                    onPageChange={pg.setPage}
                    onPageSizeChange={pg.setPageSize}
                  />
                </>
              )}
            </section>
          )}
        </>
      )}
    </>
  );
}
