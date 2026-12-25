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

import React from 'react';
import { NEEDS_ACTION } from './permitQueueFilter.js';
import type { UserPayload } from '../../core/types.js';
import type { PermitRecord } from './types.js';

/** Search, status filter, export link and the fee totals of what is shown. */
interface PermitQueueFiltersProps {
  search: string;
  setSearch: (search: string) => void;
  statusFilter: string;
  setStatusFilter: (status: string) => void;
  me?: UserPayload | null;
  loaded?: boolean;
  permits: PermitRecord[];
  filtered: PermitRecord[];
  feeTotals: { total: string; paid: string; unpaid: string };
  exportUrl: string;
}

export default function PermitQueueFilters({ search, setSearch, statusFilter, setStatusFilter, me, loaded, permits, filtered, feeTotals, exportUrl }: PermitQueueFiltersProps) {
  return (
    <div className="card">
      <div className="row">
        <div className="field field-md">
          <label htmlFor="perm-rev-search">Search Permits</label>
          <input id="perm-rev-search" type="search" placeholder="Number, parcel, address, applicant, permit type..." value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="perm-rev-status">Status</label>
          <select id="perm-rev-status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="needs_action">Needs City Action{loaded && ` (${permits.filter((p) => NEEDS_ACTION.includes(p.status)).length})`}</option>
            <option value="all">All{loaded && ` (${permits.length})`}</option>
            {me?.username && <option value="waiting_on_me">Waiting on Me</option>}
            <option value="outstanding_review">Has Outstanding Review</option>
            <option value="statutory_clock">Planning / Statutory Clocks</option>
            <option value="expiring">Expiring Soon / Expired</option>
            <option value="annual_license">Annual Licenses Only</option>
            <option value="submitted">Submitted</option>
            <option value="under_review">Under Review</option>
            <option value="needs_info">Needs Info</option>
            <option value="approved">Approved</option>
            <option value="issued">Issued</option>
            <option value="denied">Denied</option>
            <option value="closed">Closed</option>
            <option value="revoked">Revoked</option>
            <option value="withdrawn">Withdrawn</option>
            <option value="expired">Expired</option>
            <option value="cancelled">Cancelled</option>
          </select>
        </div>
        <a className="btn" href={exportUrl} download="permits_export.csv">Export CSV</a>
      </div>
      {loaded && (
        <div className="muted small-text gap-above-sm">
          Showing <strong>{filtered.length}</strong> permit(s) · Assessed Fees: <strong>{feeTotals.total}</strong> (Paid: {feeTotals.paid} · Unpaid: {feeTotals.unpaid})
        </div>
      )}
    </div>
  );
}
