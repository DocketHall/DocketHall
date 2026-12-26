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

import { handleTabListKeyDown } from '../../core/a11y.js';

export default function CalendarTabList({
  tab, setTab, rentalsOn, eventsOn, programsOn, reservationCount, eventCount, programCount,
}: {
  tab: string;
  setTab: (tab: string) => void;
  rentalsOn: boolean;
  eventsOn: boolean;
  programsOn: boolean;
  reservationCount: number;
  eventCount: number;
  /** Null until the programs have loaded, which is when their tab is first opened. */
  programCount: number | null;
}) {
  return (
    <div className="tabs" role="tablist" aria-label="Calendar management sections" onKeyDown={handleTabListKeyDown}>
      {rentalsOn && (
        <button role="tab" aria-selected={tab === 'reservations'} tabIndex={tab === 'reservations' ? 0 : -1} type="button" className={`btn sm${tab === 'reservations' ? ' active' : ''}`} onClick={() => setTab('reservations')}>
          Facility Reservations ({reservationCount})
        </button>
      )}
      {eventsOn && (
        <button role="tab" aria-selected={tab === 'events'} tabIndex={tab === 'events' ? 0 : -1} type="button" className={`btn sm${tab === 'events' ? ' active' : ''}`} onClick={() => setTab('events')}>
          City Events &amp; Closures ({eventCount})
        </button>
      )}
      {programsOn && (
        <button role="tab" aria-selected={tab === 'programs'} tabIndex={tab === 'programs' ? 0 : -1} type="button" className={`btn sm${tab === 'programs' ? ' active' : ''}`} onClick={() => setTab('programs')}>
          Programs &amp; Activities{programCount === null ? '' : ` (${programCount})`}
        </button>
      )}
    </div>
  );
}
