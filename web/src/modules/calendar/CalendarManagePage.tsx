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

import { useMemo, useState } from 'react';
import LoadError from '../../core/LoadError.jsx';
import { usePagination } from '../../core/Pagination.jsx';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import ProgramsManageTab from './ProgramsManageTab.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useFeature } from '../../core/features.js';
import CalendarTabList from './CalendarTabList.jsx';
import EventsPanel from './EventsPanel.jsx';
import ReservationEditDialog from './ReservationEditDialog.jsx';
import ReservationsPanel from './ReservationsPanel.jsx';
import { upcomingFirst } from './calendarEvents.js';
import { useCalendarData } from './useCalendarData.js';
import { useEventEditor, useEventFormState } from './useEventEditor.js';
import { useReservationActions } from './useReservationActions.js';
import { reservationToEdit } from './reservationToEdit.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import { useRows } from '../../core/useApi.js';
import type { EditingReservation } from './ReservationEditDialog.jsx';
import type { ReservationProgramOut } from '../../core/apiTypes/index.js';

const HEADINGS: Record<string, string> = { reservations: 'Reservations & Rentals', events: 'City Events', programs: 'Programs & Activities' };

export default function CalendarManagePage({ initialTab = '' }: { initialTab?: string }) {
  const showToast = useToast();
  const rentalsOn = useFeature('reservations', 'reservations');
  const programsOn = useFeature('reservations', 'programs');
  const eventsOn = useFeature('calendar', 'events');
  const tabs = useMemo(
    () => [rentalsOn && 'reservations', eventsOn && 'events', programsOn && 'programs'].filter(Boolean) as string[], // the filter drops each false
    [rentalsOn, eventsOn, programsOn],
  );
  const [tab, setTab] = useUrlTab('calendar-manage', tabs, tabs[0], initialTab);
  // The number of programs is shown from the first time their tab is opened.
  const [programsOpened, setProgramsOpened] = useState(false);
  if (tab === 'programs' && !programsOpened) setProgramsOpened(true);
  const programs = useRows<ReservationProgramOut>(programsOpened ? '/api/calendar/programs' : null);
  const [statusFilter, setStatusFilter] = useState('all');
  const [editingRes, setEditingRes] = useState<EditingReservation | null>(null);
  const [savingRes, setSavingRes] = useState(false);
  const [resErr, setResErr] = useState<unknown>(null);
  const eventForm = useEventFormState();
  const heading = HEADINGS[tab] || 'Calendar & Events';
  usePageTitle(heading);

  const { reservations, events, loading, error: loadError, reload } = useCalendarData({ statusFilter, rentalsOn, eventsOn });

  const reservationsPg = usePagination(useMemo(() => upcomingFirst(reservations), [reservations]), 25);
  const eventsPg = usePagination(useMemo(() => upcomingFirst(events), [events]), 25);

  const { busyResId, patchReservation } = useReservationActions(showToast);
  const eventEditor = useEventEditor({ form: eventForm, events, showToast });

  useEditAddress('reservation', {
    rows: reservations, editingId: editingRes?.id, open: (r) => setEditingRes(reservationToEdit(r)), close: () => setEditingRes(null),
  });

  function changeStatusFilter(next: string) {
    setStatusFilter(next);
    reservationsPg.setPage(1);
  }

  return (
    <section id="section-calendar-manage">
      <h1>{heading}</h1>

      <CalendarTabList
        tab={tab}
        setTab={setTab}
        rentalsOn={rentalsOn}
        eventsOn={eventsOn}
        programsOn={programsOn}
        reservationCount={reservations.length}
        eventCount={events.length}
        programCount={programs.data?.length ?? null}
      />

      {loadError && tab !== 'programs' && (
        <LoadError what={rentalsOn ? 'Reservations and events' : 'Events'} message={loadError} onRetry={reload} />
      )}

      {tab === 'programs' ? (
        <ProgramsManageTab />
      ) : tab === 'reservations' ? (
        <ReservationsPanel
          reservations={reservations}
          reservationsPg={reservationsPg}
          statusFilter={statusFilter}
          changeStatusFilter={changeStatusFilter}
          loading={loading}
          loadError={loadError}
          busyResId={busyResId}
          patchReservation={patchReservation}
          setEditingRes={setEditingRes}
        />
      ) : (
        <EventsPanel
          form={eventForm}
          editor={eventEditor}
          events={events}
          eventsPg={eventsPg}
          loading={loading}
          loadError={loadError}
        />
      )}

      {editingRes && (
        <ReservationEditDialog
          editingRes={editingRes}
          setEditingRes={setEditingRes}
          savingRes={savingRes}
          setSavingRes={setSavingRes}
          resErr={resErr}
          setResErr={setResErr}
          showToast={showToast}
        />
      )}
    </section>
  );
}
