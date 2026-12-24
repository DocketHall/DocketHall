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

/** The collapsible list of saved parcels. Stays mounted, so its filter and page are kept. */
export default function SavedParcels({ allParcels, parcelId, address, openParcel }) {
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
    <div className="u-mt-75 u-border-top-1px-solid-slate-200 u-pt-65">
      <div className="between u-gap-50 u-wrap-wrap">
        <div className="u-display-flex u-items-center u-gap-50 u-wrap-wrap">
          <button
            type="button"
            className="btn sm"
            aria-expanded={showTable}
            onClick={() => { setShowSavedList(!showTable); if (showTable) setParcelFilter(''); }}
          >
            <span aria-hidden="true">{showTable ? '▾' : '▸'}</span>{' '}
            {showTable ? 'Hide Saved Parcels' : `Browse Saved Parcels (${allParcels.length})`}
          </button>
          <label htmlFor="saved-parcel-filter" className="u-fs-80">Filter saved parcels</label>
          <input
            id="saved-parcel-filter"
            type="search"
            placeholder="Address, PIN, or owner"
            value={parcelFilter}
            onChange={(e) => setParcelFilter(e.target.value)}
            className="u-fs-80 u-p-p28rem-p55rem u-minw-min-285px-100pct u-w-min-285px-100pct"
          />
        </div>
        {showTable && (
          <span className="muted u-fs-80">
            {filtered.length} matching
          </span>
        )}
      </div>
      {showTable && (
        <>
          <div className="u-mt-55 u-maxh-280px u-overflow-auto u-border-1px-solid-slate-200 u-radius-6px">
            {filtered.length === 0 ? (
              <div className="muted u-p-p6rem-p75rem u-fs-85">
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
