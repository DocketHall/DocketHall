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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { api, formatDateOnly } from '../../core/api.js';
import RowActions from '../../core/RowActions.jsx';
import { PROGRAM_TYPES } from './ComplianceProgramForm.jsx';
import type { UserPayload } from '../../core/types.js';
import type { ComplianceProgram } from './types.js';

/** A property that has not passed gets a certificate only from an administrator. */
const hasPassed = (p: ComplianceProgram) => p.last_result === 'passed' && p.status !== 'non_compliant';

type Viewer = Pick<UserPayload, 'role'> | null | undefined;

const canIssueAnyway = (p: ComplianceProgram, me: Viewer) => me?.role === 'admin' && !hasPassed(p) && !p.certificate_override_at;

interface RowHandlers {
  me?: Viewer;
  load: () => Promise<unknown>;
  onRecord: (program: ComplianceProgram) => void;
  onEdit: (program: ComplianceProgram) => void;
  onIssueAnyway: (program: ComplianceProgram) => void;
}

function ComplianceProgramRow({ p, me, load, onRecord, onEdit, onIssueAnyway }: RowHandlers & { p: ComplianceProgram }) {
  return (
    <tr>
      <td>
        <div><strong>{p.property_address}</strong> ({p.unit_count} unit{p.unit_count === 1 ? '' : 's'})</div>
        <span className="badge neutral">{p.program_type}</span>
        {p.parcel_id && <span className="muted small-text gap-left">Parcel {p.parcel_id}</span>}
      </td>
      <td className="small-text">
        <div>{p.owner_name || '—'}</div>
        {p.local_agent_name && <div className="muted">Agent: {p.local_agent_name} {p.local_agent_phone}</div>}
      </td>
      <td className="small-text">
        <div>Next Due: <strong>{formatDateOnly(p.next_inspection_date, '—')}</strong> ({p.cycle_months}m)</div>
        <div>
          {p.due_status === 'overdue' && p.status === 'non_compliant' && <span className="badge disabled">Non-Compliant</span>}{' '}
          {p.due_status === 'overdue' && <span className="badge disabled">Overdue ({Math.abs(Number(p.days_until_due))}d)</span>}
          {p.due_status === 'due_soon' && <span className="badge draft">Due in {p.days_until_due}d</span>}
          {p.due_status === 'ok' && <span className="badge active">On Schedule</span>}
          {p.due_status !== 'overdue' && p.due_status !== 'due_soon' && p.due_status !== 'ok' && (
            <span className="badge disabled">{p.due_status.replace('_', ' ')}</span>
          )}
        </div>
      </td>
      <td className="small-text">
        <div>{p.last_result} {p.last_inspected_date ? `(${formatDateOnly(p.last_inspected_date)})` : ''}</div>
        {(hasPassed(p) || p.certificate_override_at) && (
          <a href={`/api/permits/compliance-programs/${p.id}/certificate`} target="_blank" rel="noreferrer">
            Cert {p.certificate_number || `PROG-${p.id}`} PDF
          <span className="sr-only"> (opens in new tab)</span></a>
        )}
      </td>
      <td>
        <RowActions label={`More actions for compliance program for ${p.property_address}`}>
          <button
            type="button"
            className="btn sm primary"
            aria-label={`Record inspection for ${p.property_address}`}
            onClick={() => onRecord(p)}
          >
            Record Inspection
          </button>
          <button
            type="button"
            className="btn sm"
            aria-label={`Edit compliance program for ${p.property_address}`}
            onClick={() => onEdit(p)}
          >
            Edit
          </button>
          {canIssueAnyway(p, me) && (
            <button
              type="button"
              className="btn sm"
              aria-label={`Issue certificate anyway for ${p.property_address}`}
              onClick={() => onIssueAnyway(p)}
            >
              Issue Certificate Anyway
            </button>
          )}
          <button
            type="button"
            className="btn sm danger"
            aria-label={`Delete compliance program for ${p.property_address}`}
            onClick={async () => {
              if (!(await confirmAction(`Delete compliance program for "${p.property_address}"?`))) return;
              await api(`/api/permits/compliance-programs/${p.id}`, { method: 'DELETE' });
              await load();
            }}
          >
            Delete
          </button>
        </RowActions>
      </td>
    </tr>
  );
}

/** The directory of registered properties, with its search and filters. */
interface ComplianceProgramListProps extends RowHandlers {
  items: ComplianceProgram[];
  q: string;
  setQ: (q: string) => void;
  typeFilter: string;
  setTypeFilter: (type: string) => void;
  statusFilter: string;
  setStatusFilter: (status: string) => void;
  loadError?: string;
  setLoadError: (error: string) => void;
}

export default function ComplianceProgramList({
  items, me, q, setQ, typeFilter, setTypeFilter, statusFilter, setStatusFilter, loadError, setLoadError, load, onRecord, onEdit, onIssueAnyway,
}: ComplianceProgramListProps) {
  return (
    <div className="card">
      <div className="between wraps-head">
        <h2 className="flush">Registered Compliance Properties ({items.length})</h2>
        <div className="cluster">
          <label className="labelled-field">
            <span>Search address, owner, agent, cert #</span>
            <input type="search" value={q} onChange={(e) => setQ(e.target.value)} />
          </label>
          <label className="labelled-field">
            <span>Type Filter</span>
            <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
              <option value="">All Program Types</option>
              {PROGRAM_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </label>
          <label className="labelled-field">
            <span>Status Filter</span>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="">All Statuses</option>
              <option value="active">Active</option>
              <option value="non_compliant">Non-Compliant</option>
              <option value="suspended">Suspended</option>
              <option value="inactive">Inactive</option>
            </select>
          </label>
        </div>
      </div>

      {loadError ? (
        <div className="error-msg" role="alert">
          {loadError}{' '}
          <button type="button" className="btn sm" onClick={() => load().then(() => setLoadError('')).catch((e) => setLoadError(e.message))}>Try Again</button>
        </div>
      ) : items.length === 0 ? (
        <EmptyState>No compliance programs match your filter.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Registered Compliance Properties" className="scroll-x">
        <DataTable aria-label="Registered Compliance Properties">
          <thead>
            <tr>
              <th scope="col">Property &amp; Program</th>
              <th scope="col">Owner / Local Agent</th>
              <th scope="col">Schedule &amp; Due</th>
              <th scope="col">Last Result / Cert</th>
              <th scope="col" className="col-actions">Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.map((p) => (
              <ComplianceProgramRow key={p.id} p={p} me={me} load={load} onRecord={onRecord} onEdit={onEdit} onIssueAnyway={onIssueAnyway} />
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
