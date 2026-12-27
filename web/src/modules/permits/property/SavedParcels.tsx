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

import React, { useMemo, useState } from 'react';
import Pagination, { usePagination } from '../../../core/Pagination.jsx';
import SavedParcelsTable from './SavedParcelsTable.jsx';
import type { ListedParcel } from '../detailTypes.js';
import { SEARCH_LENGTH } from '../../../core/searchWords.js';

/** The collapsible list of saved parcels. Stays mounted, so its filter and page are kept. */
export default function SavedParcels({ allParcels, parcelId, address, openParcel }: {
  allParcels: ListedParcel[]; parcelId: string; address: string; openParcel: (parcelId: string, address: string) => void;
}) {
  const [showSavedList, setShowSavedList] = useState(false);
  const [parcelFilter, setParcelFilter] = useState('');
  const parcelQueryNorm = (parcelFilter || parcelId || address).trim().toLowerCase();
  const filteredParcels = useMemo(() => (
    parcelQueryNorm
      ? allParcels.filter((pr) => (
        (pr.parcel_id || '').toLowerCase().includes(parcelQueryNorm)
        || (pr.address || '').toLowerCase().includes(parcelQueryNorm)
        || (pr.owner_name || '').toLowerCase().includes(parcelQueryNorm)
      ))
      : allParcels
  ), [allParcels, parcelQueryNorm]);
  const parcelPg = usePagination(filteredParcels, 25);

  if (!allParcels.length) return null;
  const q = parcelQueryNorm;
  const filtered = filteredParcels;
  const showTable = showSavedList || Boolean(parcelFilter.trim());
  return (
    <div className="divided">
      <div className="between wraps">
        <div className="cluster-center">
          <button
            type="button"
            className="btn sm"
            aria-expanded={showTable}
            onClick={() => { setShowSavedList(!showTable); if (showTable) setParcelFilter(''); }}
          >
            <span aria-hidden="true">{showTable ? '▾' : '▸'}</span>{' '}
            {showTable ? 'Hide Saved Parcels' : `Browse Saved Parcels (${allParcels.length})`}
          </button>
          <label htmlFor="saved-parcel-filter" className="small-text">Filter saved parcels</label>
          <input
            id="saved-parcel-filter"
            maxLength={SEARCH_LENGTH}
            type="search"
            placeholder="Address, PIN, or owner"
            value={parcelFilter}
            onChange={(e) => setParcelFilter(e.target.value)}
            className="input-sm"
          />
        </div>
        {showTable && (
          <span className="muted small-text">
            {filtered.length} matching
          </span>
        )}
      </div>
      {showTable && (
        <>
          <div className="panel scroll-y gap-above-sm">
            {filtered.length === 0 ? (
              <div className="muted small-text box-pad-sm">
                No saved parcels match &ldquo;{q}&rdquo;.
              </div>
            ) : (
              <SavedParcelsTable rows={parcelPg.pageItems} openParcel={openParcel} />
            )}
          </div>
          <Pagination
            page={parcelPg.page}
            totalPages={parcelPg.totalPages}
            totalItems={parcelPg.totalItems}
            pageSize={parcelPg.pageSize}
            onPageChange={parcelPg.setPage}
            onPageSizeChange={parcelPg.setPageSize}
          />
        </>
      )}
    </div>
  );
}
