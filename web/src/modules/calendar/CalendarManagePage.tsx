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
import { useTab } from '../../core/address.js';
import ProgramsManageTab from './ProgramsManageTab.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useFeature } from '../../core/features.js';
import CalendarTabList from './CalendarTabList.jsx';
import AgreementDialog from './AgreementDialog.jsx';
import DepositDialog from './DepositDialog.jsx';
import EventsPanel from './EventsPanel.jsx';
import ReservationEditDialog from './ReservationEditDialog.jsx';
import ReservationsPanel from './ReservationsPanel.jsx';
import { upcomingFirst } from './calendarEvents.js';
import { useCalendarData } from './useCalendarData.js';
import { useReservationActions } from './useReservationActions.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import { useRows } from '../../core/useApi.js';
import type { Reservation } from './types.js';
import type { ReservationProgramOut } from '../../core/apiTypes/index.js';

const HEADINGS: Record<string, string> = { reservations: 'Reservations & Rentals', events: 'City Events', programs: 'Programs & Activities' };

export default function CalendarManagePage() {
  const showToast = useToast();
  const rentalsOn = useFeature('reservations', 'reservations');
  const programsOn = useFeature('reservations', 'programs');
  const eventsOn = useFeature('calendar', 'events');
  const tabs = useMemo(
    () => [rentalsOn && 'reservations', eventsOn && 'events', programsOn && 'programs'].filter(Boolean) as string[], // the filter drops each false
    [rentalsOn, eventsOn, programsOn],
  );
  const [tab, setTab] = useTab('calendar-manage', tabs);
  // The number of programs is shown from the first time their tab is opened.
  const [programsOpened, setProgramsOpened] = useState(false);
  if (tab === 'programs' && !programsOpened) setProgramsOpened(true);
  const programs = useRows<ReservationProgramOut>(programsOpened ? '/api/calendar/programs' : null);
  const [statusFilter, setStatusFilter] = useState('all');
  const [editingRes, setEditingRes] = useState<Reservation | null>(null);
  const [agreementRes, setAgreementRes] = useState<Reservation | null>(null);
  const [depositRes, setDepositRes] = useState<Reservation | null>(null);
  const heading = HEADINGS[tab] || 'Calendar & Events';
  usePageTitle(heading);

  const { reservations, events, loading, error: loadError, reload } = useCalendarData({ statusFilter, rentalsOn, eventsOn });

  const reservationsPg = usePagination(useMemo(() => upcomingFirst(reservations), [reservations]), 25);
  const eventsPg = usePagination(useMemo(() => upcomingFirst(events), [events]), 25);

  const { busyResId, patchReservation } = useReservationActions(showToast);

  useEditAddress('reservation', {
    rows: reservations, editingId: editingRes?.id, open: setEditingRes, close: () => setEditingRes(null),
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
          setDepositRes={setDepositRes}
          setAgreementRes={setAgreementRes}
        />
      ) : (
        <EventsPanel
          events={events}
          eventsPg={eventsPg}
          loading={loading}
          loadError={loadError}
        />
      )}

      {agreementRes && <AgreementDialog key={agreementRes.id} reservation={agreementRes} onClose={() => setAgreementRes(null)} />}
      {depositRes && <DepositDialog key={depositRes.id} reservation={depositRes} onClose={() => setDepositRes(null)} />}
      {editingRes && (
        <ReservationEditDialog key={editingRes.id} reservation={editingRes} onClose={() => setEditingRes(null)} />
      )}
    </section>
  );
}
