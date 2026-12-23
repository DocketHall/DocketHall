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

import { useEffect, useMemo, useState } from 'react';
import { usePagination } from '../../core/Pagination.jsx';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import ProgramsManageTab from './ProgramsManageTab.jsx';
import SpotsManageTab from './SpotsManageTab.jsx';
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

export default function CalendarManagePage({ initialTab = '' }) {
  const showToast = useToast();
  const rentalsOn = useFeature('reservations', 'reservations');
  const programsOn = useFeature('reservations', 'programs');
  const spotsOn = useFeature('reservations', 'spot_reservations');
  const eventsOn = useFeature('calendar', 'events');
  const tabs = useMemo(
    () => [rentalsOn && 'reservations', eventsOn && 'events', programsOn && 'programs', spotsOn && 'spots'].filter(Boolean),
    [rentalsOn, eventsOn, programsOn, spotsOn],
  );
  const [tab, setTab] = useUrlTab('calendar-manage', tabs, tabs[0], initialTab);
  const [programCount, setProgramCount] = useState(0);
  const [statusFilter, setStatusFilter] = useState('all');
  const [editingRes, setEditingRes] = useState(null);
  const [savingRes, setSavingRes] = useState(false);
  const [resErr, setResErr] = useState(null);
  const eventForm = useEventFormState();
  usePageTitle({ reservations: 'Facility Reservations', events: 'City Events and Closures', programs: 'Programs and Activities' }[tab]);

  const { reservations, events, loading, loadError, loadAll } = useCalendarData({ statusFilter, rentalsOn, eventsOn });

  const reservationsPg = usePagination(useMemo(() => upcomingFirst(reservations), [reservations]), 25);
  const eventsPg = usePagination(useMemo(() => upcomingFirst(events), [events]), 25);

  const { busyResId, patchReservation } = useReservationActions({ loadAll, showToast });
  const eventEditor = useEventEditor({ form: eventForm, events, loadAll, showToast });

  function changeStatusFilter(next) {
    setStatusFilter(next);
    reservationsPg.setPage(1);
  }

  useEffect(() => {
    const onAiAction = () => loadAll();
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  return (
    <section id="section-calendar-manage">
      <h1>{rentalsOn ? 'Reservations & Events' : 'Calendar & Events'}</h1>

      <CalendarTabList
        tab={tab}
        setTab={setTab}
        rentalsOn={rentalsOn}
        eventsOn={eventsOn}
        programsOn={programsOn}
        spotsOn={spotsOn}
        reservationCount={reservations.length}
        eventCount={events.length}
        programCount={programCount}
      />

      {loadError && tab !== 'programs' && tab !== 'spots' && (
        <div role="alert" className="error-msg">
          {rentalsOn ? 'Reservations and events' : 'Events'} could not be loaded: {loadError}{' '}
          <button type="button" className="btn sm" onClick={loadAll}>Try Again</button>
        </div>
      )}

      {tab === 'spots' ? (
        <SpotsManageTab />
      ) : tab === 'programs' ? (
        <ProgramsManageTab onCountChange={setProgramCount} />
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
          loadAll={loadAll}
        />
      ) : (
        <EventsPanel
          form={eventForm}
          editor={eventEditor}
          events={events}
          eventsPg={eventsPg}
          loading={loading}
          loadError={loadError}
          loadAll={loadAll}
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
          loadAll={loadAll}
          showToast={showToast}
        />
      )}
    </section>
  );
}
