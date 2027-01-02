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

import FilterChips from '../../core/FilterChips.jsx';
import LoadError from '../../core/LoadError.jsx';
import React from 'react';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { hasPermission } from '../../core/api.js';
import { listOf, together } from '../../core/loaded.js';
import { useApi } from '../../core/useApi.js';
import SpotMapsPanel from './SpotMapsPanel.jsx';
import SpotOrdersPanel from './SpotOrdersPanel.jsx';
import SpotPeriodsPanel from './SpotPeriodsPanel.jsx';
import SpotWaitlistPanel from './SpotWaitlistPanel.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useTab } from '../../core/address.js';
import type { UserPayload } from '../../core/types.js';
import type { PermitTypeChoiceOut, SpotMapOut, StaffSpotPeriodOut } from '../../core/apiTypes/index.js';

const SAID = { fallback: 'Spot sales could not be loaded.' };
const VIEWS: [string, string][] = [['orders', 'Reservations'], ['maps', 'Maps & Layout'], ['periods', 'Seasons & Sales'], ['waitlist', 'Waiting List']];
const VIEW_IDS = VIEWS.map(([id]) => id);

export default function SpotsManagePage({ me = null }: { me?: UserPayload | null }) {
  const [view, setView] = useTab('spots', VIEW_IDS);
  usePageTitle(VIEWS.find(([id]) => id === view)?.[1]);
  const keepRef = useKeepFocus();
  const mapsRead = useApi<SpotMapOut[]>('/api/calendar/spots/maps', SAID);
  const periodsRead = useApi<StaffSpotPeriodOut[]>('/api/calendar/spots/periods', SAID);
  const permitTypes = useApi<PermitTypeChoiceOut[]>('/api/calendar/spots/permit-types', SAID);
  const { loading, error, reload } = together(mapsRead, periodsRead, permitTypes);
  const maps = listOf(mapsRead.data);
  const periods = listOf(periodsRead.data);

  return (
    <section id="section-spots" ref={keepRef}>
      <h1>Pick-a-Spot</h1>
      <FilterChips label="Spot reservation views" className="row gap-below" choices={VIEWS.map(([id, label]) => ({ id, label }))} value={view} onChange={setView} />
      {error && <LoadError message={error} onRetry={reload} />}
      {loading ? <LoadingSkeleton variant="table" />
        : view === 'maps' ? <SpotMapsPanel maps={maps} permitTypes={listOf(permitTypes.data)} canChoosePermit={hasPermission(me, 'permits.manage')} />
          : view === 'periods' ? <SpotPeriodsPanel maps={maps} periods={periods} />
            : view === 'waitlist' ? <SpotWaitlistPanel maps={maps} periods={periods} />
            : <SpotOrdersPanel maps={maps} periods={periods} />}
    </section>
  );
}
