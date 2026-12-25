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
import { TRIAGE_LABELS } from './constants.js';

interface AuditFiltersProps {
  moduleFilter: string;
  setModuleFilter: (value: string) => void;
  statusFilter: string;
  setStatusFilter: (value: string) => void;
  triageFilter: string;
  setTriageFilter: (value: string) => void;
}

export default function AuditFilters({ moduleFilter, setModuleFilter, statusFilter, setStatusFilter, triageFilter, setTriageFilter }: AuditFiltersProps) {
  return (
    <div className="cluster gap-below">
      <select value={moduleFilter} onChange={(e) => setModuleFilter(e.target.value)} aria-label="Filter by module" className="fit-width">
        <option value="all">All modules</option>
        <option value="Agendas">Agendas</option>
        <option value="City Notices">City Notices</option>
        <option value="City Code">City Code</option>
        <option value="Records">Records</option>
        <option value="Permits">Permits</option>
        <option value="Complaints">Complaints</option>
        <option value="Records Requests">Records Requests</option>
      </select>
      <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Filter by compliance status" className="fit-width">
        <option value="all">All statuses</option>
        <option value="non_compliant">Non-Compliant only</option>
        <option value="needs_attention">Needs Attention only</option>
        <option value="needs_review">Needs human review only</option>
      </select>
      <select value={triageFilter} onChange={(e) => setTriageFilter(e.target.value)} aria-label="Filter by triage status" className="fit-width">
        <option value="all">All triage states</option>
        {Object.entries(TRIAGE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        <option value="companion_approved">Web version published</option>
        <option value="stale_companion">Web version out of date</option>
      </select>
    </div>
  );
}
