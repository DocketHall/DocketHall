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

import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import TabList from '../../../core/TabList.jsx';
import RouteMap from './RouteMap.jsx';
import QueueCard from './QueueCard.jsx';
import { todayIso } from '../../../core/api.js';
import type { QueuedInspection } from './storage.js';
import type { MapParcel, Me } from '../detailTypes.js';
import { hasEveryWord, SEARCH_LENGTH } from '../../../core/searchWords.js';

/** Whether a visit belongs under this tab. */
function isUnder(tab: string, ins: QueuedInspection, myName: string) {
  if (tab === 'completed') return ins.result !== 'scheduled' && ins.result !== 'cancelled';
  if (tab === 'cancelled') return ins.result === 'cancelled';
  if (ins.result !== 'scheduled') return tab === 'map';
  if (tab === 'today') return !ins.scheduled_date || ins.scheduled_date <= todayIso();
  if (tab === 'mine') return !myName || (ins.inspector || '').toLowerCase().includes(myName);
  return true;
}

export default function QueueView({ tab, setTab, search, setSearch, queue, parcels, loading, me, draftIds, pendingIds, onOpen }: {
  tab: string; setTab: (tab: string) => void; search: string; setSearch: (search: string) => void;
  queue: QueuedInspection[]; parcels: MapParcel[]; loading: boolean; me?: Me | null;
  draftIds: Set<string>; pendingIds: Set<string>; onOpen: (id: number) => void;
}) {
  const myName = (me?.username || '').toLowerCase();
  const visits = queue.filter((ins) => (
    isUnder(tab, ins, myName) && hasEveryWord(search, ins.permit_number, ins.property_address, ins.inspection_type, ins.inspector)
  ));
  const openInspection = (ins: QueuedInspection) => onOpen(ins.id);
  return (
    <div className="card">
      <div className="cluster-between gap-below">
        <TabList
          label="Field inspection views"
          className="flush"
          tab={tab}
          onTab={setTab}
          tabs={[
            ['today', "Today's Queue"],
            ['mine', 'Assigned to Me'],
            ['scheduled', 'All Scheduled'],
            ['map', 'Route Map'],
            ['completed', 'Completed'],
            ['cancelled', 'Cancelled'],
          ]}
        />
        <label className="labelled-field narrow">
          <span>Search permit or address</span>
          <input maxLength={SEARCH_LENGTH} type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
        </label>
      </div>

          {tab === 'map' ? (
            <RouteMap parcels={parcels} queue={queue} openInspection={openInspection} />
          ) : loading && !queue.length ? (
        <LoadingSkeleton variant="table" label="Loading inspections…" />
      ) : !visits.length ? (
        <p className="muted flush">No inspections match this queue view.</p>
      ) : (
            <div className="stack-md">
              {visits.map((ins) => (
                <QueueCard key={ins.id} ins={ins} hasDraft={draftIds.has(String(ins.id))} waiting={pendingIds.has(String(ins.id))} openInspection={openInspection} />
              ))}
            </div>
      )}
    </div>
  );
}
