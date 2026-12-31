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


import React, { useState } from 'react';
import OrdinancePresets from './OrdinancePresets.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import Tag from '../../core/Tag.jsx';
import { withTold } from '../../core/mailStatus.js';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { api, formatDateOnly } from '../../core/api.js';
import LoadError from '../../core/LoadError.jsx';
import { useOrdinancePresets } from './useOrdinancePresets.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { holdFocus } from '../../core/holdFocus.js';
import { WorkOrderPlace, WorkOrderReporter } from './manage/WorkOrderSource.jsx';
import RowActions from '../../core/RowActions.jsx';
import type { Dispatch, FormEvent, SetStateAction } from 'react';
import type { useToast } from '../../core/toast.jsx';
import { orderToEdit } from './manage/caseForms.js';
import type { IntakeForm } from './manage/caseForms.js';
import type { EditingWorkOrder } from './manage/WorkOrderDialog.jsx';
import type { WorkOrder, ReinspectionDue } from './types.js';
import { inWords } from '../../core/words.js';
import WordOptions from '../../core/WordOptions.jsx';
import { SEARCH_LENGTH } from '../../core/searchWords.js';
import type { StaffWorkOrderOut } from '../../core/apiTypes/index.js';

type ShowToast = ReturnType<typeof useToast>;

/** What these tabs read of a list from usePagedList. */
interface ListState {
  error: string;
  loading: boolean;
  reload: () => void;
}

export function WorkOrdersTab({ list, woList, setWoList, setEditingWo, canDelete, showToast }: {
  list: ListState;
  woList: WorkOrder[];
  setWoList: Dispatch<SetStateAction<WorkOrder[]>>;
  setEditingWo: (editing: EditingWorkOrder) => void;
  canDelete: boolean;
  showToast: ShowToast;
}) {
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = woList.filter((wo) => {
    if (status && wo.status !== status) return false;
    const text = [wo.work_order_number, wo.category, wo.asset_id, wo.location, wo.description, wo.assigned_crew, wo.reporter_name, wo.reporter_email].join(' ').toLowerCase();
    return words.every((word) => text.includes(word));
  });
  return (
        <div className="card">
          <h2 className="flush-top">Public Works &amp; 311 Work Orders ({shown.length === woList.length ? woList.length : `${shown.length} of ${woList.length}`})</h2>
          <p className="muted flush-top small-text">Changing a work order&rsquo;s status saves at once. Whoever reported it is emailed when work starts, is completed or is cancelled.</p>
          {woList.length > 0 && (
            <div className="cluster-center">
              <input maxLength={SEARCH_LENGTH} type="search" aria-label="Search work orders" placeholder="Search work orders…" value={search} onChange={(e) => setSearch(e.target.value)} className="min-lg" />
              <select aria-label="Filter work orders by status" className="fit-width" value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="">All Statuses</option>
                <WordOptions kind="work_order_status" />
              </select>
            </div>
          )}
          {list.error && <LoadError message={list.error} onRetry={list.reload} />}
          {list.loading && !woList.length ? (
            <LoadingSkeleton variant="table" label="Loading work orders…" />
          ) : !woList.length ? !list.error && (
            <EmptyState>No Public Works work orders yet.</EmptyState>
          ) : !shown.length ? (
            <EmptyState>No work orders match your search.</EmptyState>
          ) : (
            <div role="region" tabIndex={0} aria-label="Public Works & 311 Work Orders" className="scroll-x">
            <DataTable aria-label="Public Works & 311 Work Orders">
              <thead>
                <tr>
                  <th scope="col">WO #</th>
                  <th scope="col">Category &amp; Asset</th>
                  <th scope="col">Location &amp; Description</th>
                  <th scope="col">Crew</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((wo) => (
                  <tr key={wo.id}>
                    <td className="small-text"><strong>{wo.work_order_number}</strong><div className="muted small-text">{inWords('work_order_priority', wo.priority)}</div></td>
                    <td className="small-text">{wo.category}{wo.asset_id && <div className="muted small-text">Asset: {wo.asset_id}</div>}</td>
                    <td className="small-text"><WorkOrderPlace wo={wo} /><div className="muted small-text">{wo.description}</div>
                      <WorkOrderReporter wo={wo} />
                      {wo.has_photo && (
                        <a className="small-text" href={`/api/complaints/work-orders/${wo.id}/photo`} target="_blank" rel="noreferrer">
                          View Photo<span className="sr-only"> for {wo.work_order_number} (opens in new tab)</span>
                        </a>
                      )}
                    </td>
                    <td>{wo.assigned_crew || 'Unassigned'}</td>
                    <td>
                      <select
                        className="input fit-width"
                        aria-label={`Status for work order ${wo.work_order_number}`}
                        title="Saves when changed"
                        value={wo.status}
                        onChange={async (e) => {
                          const status = e.target.value;
                          const updated = await api<StaffWorkOrderOut>(`/api/complaints/work-orders/${wo.id}`, {
                            method: 'PATCH',
                            body: JSON.stringify({ status }),
                          });
                          setWoList((prev) => prev.map((x) => (x.id === wo.id ? updated : x)));
                          showToast(withTold('Work order updated', updated), 'ok');
                        }}
                      >
                        <WordOptions kind="work_order_status" />
                      </select>
                      <RowActions label={`More actions for work order ${wo.work_order_number}`} focusGroup="work-order">
                        <button
                          type="button"
                          className="btn sm"
                          aria-label={`Edit work order ${wo.work_order_number}`}
                          onClick={() => setEditingWo(orderToEdit(wo))}
                        >
                          Edit
                        </button>
                        {canDelete && (
                          <button
                            type="button"
                            className="btn sm danger"
                            aria-label={`Delete work order ${wo.work_order_number}`}
                            data-focus-group="work-order"
                            onClick={async (e) => {
                              const restore = holdFocus(e.currentTarget);
                              await api(`/api/complaints/work-orders/${wo.id}`, { method: 'DELETE' });
                              setWoList((prev) => prev.filter((x) => x.id !== wo.id));
                              showToast('Work order deleted', 'ok');
                              restore();
                            }}
                          >
                            Delete
                          </button>
                        )}
                      </RowActions>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            </div>
          )}
        </div>
  );
}

export function ReinspectionQueueTab({ list, onOpen }: { list: ListState & { items: ReinspectionDue[] }; onOpen: (id: number) => void }) {
  const reinspQueue = list.items;
  return (
        <div className="card">
          <h2 className="flush-top">Reinspection &amp; NOV Compliance Queue</h2>
          {list.error && <LoadError message={list.error} onRetry={list.reload} />}
          {list.loading && !reinspQueue.length ? (
            <LoadingSkeleton variant="table" label="Loading the reinspection queue…" />
          ) : reinspQueue.length === 0 ? !list.error && (
            <EmptyState>No open cases with scheduled reinspections or NOV deadlines.</EmptyState>
          ) : (
            <div role="region" tabIndex={0} aria-label="Reinspection & NOV Compliance Queue" className="scroll-x">
            <DataTable aria-label="Reinspection & NOV Compliance Queue">
              <thead>
                <tr>
                  <th scope="col">Case #</th>
                  <th scope="col">Property</th>
                  <th scope="col">Stage</th>
                  <th scope="col">Reinspection</th>
                  <th scope="col">NOV Deadline</th>
                  <th scope="col">Open</th>
                </tr>
              </thead>
              <tbody>
                {reinspQueue.map((rq) => (
                  <tr key={rq.id} style={{ borderBottom: '1px solid var(--cd-gray-100)', background: rq.is_overdue ? 'var(--cd-red-50)' : 'transparent' }}>
                    <td>
                      <strong>{rq.complaint_number}</strong>
                      {rq.is_overdue && <Tag tone="danger" className="gap-left">Overdue</Tag>}
                    </td>
                    <td>{rq.subject_property_address || '—'}</td>
                    <td><Tag>{inWords('enforcement_stage', rq.enforcement_stage)}</Tag></td>
                    <td>{formatDateOnly(rq.reinspection_date, '—')}</td>
                    <td>{formatDateOnly(rq.nov_compliance_deadline, '—')}</td>
                    <td>
                      <button
                        type="button"
                        className="btn sm"
                        aria-label={`Open reinspection ${rq.complaint_number || rq.id}`}
                        onClick={() => onOpen(rq.id)}
                      >
                        Open
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            </div>
          )}
        </div>
  );
}

export function OralIntakeTab({ oralForm, setOralForm, handleLogOral, saving, error }: {
  oralForm: IntakeForm;
  setOralForm: (form: IntakeForm) => void;
  handleLogOral: (e: FormEvent<HTMLFormElement>) => void;
  saving: boolean;
  error: unknown;
}) {
  const ordinances = useOrdinancePresets();
  return (
        <form className="card stack" onSubmit={handleLogOral}>
          <h2 className="flush">Log Oral, Anonymous, or Written Complaint</h2>
          <div className="field-row">
            <label>
              <div className="muted small-text">Intake Channel</div>
              <select
                className="input"
                data-field="intake_channel"
                value={oralForm.intake_channel}
                onChange={(e) => setOralForm({ ...oralForm, intake_channel: e.target.value })}
              >
                <WordOptions kind="intake_channel" />
              </select>
            </label>
            <label>
              <div className="muted small-text">Complainant Name (Confidential)</div>
              <input
                className="input"
                data-field="complainant_name"
                value={oralForm.complainant_name}
                onChange={(e) => setOralForm({ ...oralForm, complainant_name: e.target.value })}
              />
            </label>
            <label>
              <div className="muted small-text">Complainant Phone (Confidential)</div>
              <input
                className="input"
                data-field="complainant_phone"
                value={oralForm.complainant_phone}
                onChange={(e) => setOralForm({ ...oralForm, complainant_phone: e.target.value })}
              />
            </label>
            <label>
              <div className="muted small-text">Property / Location</div>
              <input
                className="input"
                data-field="subject_property_address"
                value={oralForm.subject_property_address}
                onChange={(e) => setOralForm({ ...oralForm, subject_property_address: e.target.value })}
              />
            </label>
            <label>
              <div className="muted small-text">Ordinance Section</div>
              <input
                className="input"
                list="staff-ordinance-presets"
                data-field="ordinance_section"
                value={oralForm.ordinance_section}
                onChange={(e) => setOralForm({ ...oralForm, ordinance_section: e.target.value })}
              />
            </label>
          </div>
          <OrdinancePresets id="staff-ordinance-presets" ordinances={ordinances} />
          <label>
            <div className="muted small-text">Conduct Description<RequiredMark /></div>
            <textarea
              className="input"
              rows={3}
              required
              data-field="conduct_description"
                value={oralForm.conduct_description}
              onChange={(e) => setOralForm({ ...oralForm, conduct_description: e.target.value })}
            />
          </label>
          <FormError error={error} />
          <div className="cluster">
            <BusyButton type="submit" className="btn primary" busy={saving}>{saving ? 'Saving…' : 'Save Complaint'}</BusyButton>
          </div>
        </form>
  );
}
