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

export default function AuditFilters({ moduleFilter, setModuleFilter, statusFilter, setStatusFilter, triageFilter, setTriageFilter }) {
  return (
    <div style={{ display: 'flex', gap: '.6rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
      <select value={moduleFilter} onChange={(e) => setModuleFilter(e.target.value)} aria-label="Filter by module" style={{ width: 'auto' }}>
        <option value="all">All modules</option>
        <option value="Agendas">Agendas</option>
        <option value="City Notices">City Notices</option>
        <option value="City Code">City Code</option>
        <option value="Records">Records</option>
      </select>
      <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Filter by compliance status" style={{ width: 'auto' }}>
        <option value="all">All statuses</option>
        <option value="non_compliant">Non-Compliant only</option>
        <option value="needs_attention">Needs Attention only</option>
        <option value="needs_review">Needs human review only</option>
      </select>
      <select value={triageFilter} onChange={(e) => setTriageFilter(e.target.value)} aria-label="Filter by triage status" style={{ width: 'auto' }}>
        <option value="all">All triage buckets</option>
        <option value="active">Active only</option>
        <option value="archive_candidate">Archive candidates</option>
        <option value="archived_exempt">Archived reference (exempt)</option>
        <option value="companion_approved">Companion approved</option>
        <option value="stale_companion">Stale companions</option>
      </select>
    </div>
  );
}
