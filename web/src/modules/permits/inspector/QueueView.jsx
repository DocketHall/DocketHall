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

import { handleTabListKeyDown } from '../../../core/a11y.js';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import RouteMap from './RouteMap.jsx';
import QueueCard from './QueueCard.jsx';

export default function QueueView({ vm }) {
  const { tab, setTab, search, setSearch, parcels, queue, openInspection, loading, filteredQueue, pendingIds } = vm;
  return (
    <div className="card">
      <div className="u-display-flex u-gap-75 u-wrap-wrap u-mb-75 u-items-center u-justify-space-between">
        <div className="tabs u-mb-0" role="tablist" aria-label="Field inspection views" onKeyDown={handleTabListKeyDown}>
          {[
            ['today', "Today's Queue"],
            ['mine', 'Assigned to Me'],
            ['scheduled', 'All Scheduled'],
            ['map', 'Route Map'],
            ['completed', 'Completed'],
          ].map(([k, lbl]) => (
            <button role="tab" aria-selected={tab === k} tabIndex={tab === k ? 0 : -1}
              key={k}
              type="button"
              className={`btn sm${tab === k ? ' active' : ''}`}
              onClick={() => setTab(k)}
            >
              {lbl}
            </button>
          ))}
        </div>
        <label className="labelled-field u-flex-0-1-260px">
          <span>Search permit or address</span>
          <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
        </label>
      </div>

          {tab === 'map' ? (
            <RouteMap parcels={parcels} queue={queue} openInspection={openInspection} />
          ) : loading && !queue.length ? (
        <LoadingSkeleton variant="table" label="Loading inspections…" />
      ) : !filteredQueue.length ? (
        <p className="muted u-m-0">No inspections match this queue view.</p>
      ) : (
            <div className="u-display-grid u-gap-50">
              {filteredQueue.map((ins) => (
                <QueueCard key={ins.id} ins={ins} hasDraft={pendingIds.has(String(ins.id))} openInspection={openInspection} />
              ))}
            </div>
      )}
    </div>
  );
}
