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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { api, formatDateOnly } from '../../core/api.js';
import { downloadCsv } from '../../core/csv.js';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import LoadError from '../../core/LoadError.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import BusyButton from '../../core/BusyButton.jsx';
import RowActions from '../../core/RowActions.jsx';
import { confirmFileToSend } from '../../core/confirmFileToSend.js';
import type { Dispatch, SetStateAction } from 'react';
import type { useToast } from '../../core/toast.jsx';
import type { useRecordLists } from './useRecordLists.js';
import type { EditingFoia, FoiaRequest, Thrown } from './types.js';

export default function FoiaRequestsTab({ list, canManage, setEditingFoia, showToast }: {
  list: ReturnType<typeof useRecordLists>['foiaList'];
  canManage: boolean;
  setEditingFoia: (editing: EditingFoia) => void;
  showToast: ReturnType<typeof useToast>;
}) {
  const foiaItems: FoiaRequest[] = list.items;
  // usePagedList is JavaScript, and strict mode reads its empty list as never[].
  const setFoiaItems = list.setItems as Dispatch<SetStateAction<FoiaRequest[]>>;
  const pg = usePagination(foiaItems, 25);
  const [exporting, setExporting] = useState(false);

  async function exportCsv() {
    setExporting(true);
    try {
      const all = await fetchAllPages('/api/records/requests', { maxPages: Infinity });
      downloadCsv('foia-requests.csv', [
        ['Request #', 'Requester', 'Email', 'Subject', 'Assigned To', 'Due Date', 'Status', 'Phone'],
        ...all.map((f: FoiaRequest) => [f.request_number, f.requester_name, f.requester_email, f.subject, f.assigned_to, f.due_date, f.status, f.requester_phone]),
      ]);
    } catch (err) {
      showToast((err as Thrown).message || 'The export failed', 'error');
    } finally {
      setExporting(false);
    }
  }

  return (
        <div className="card">
          <div className="between gap-below">
            <h2 className="card-title">Public Records / FOIA Requests ({foiaItems.length}{list.hasMore ? '+' : ''})</h2>
            {foiaItems.length > 0 && (
              <BusyButton
                type="button"
                className="btn sm"
                busy={exporting}
                onClick={exportCsv}
              >
                {exporting ? 'Exporting…' : 'Export FOIA CSV'}
              </BusyButton>
            )}
          </div>
          {canManage && foiaItems.length > 0 && <p id="foia-autosave-hint" className="muted">A request's status saves as soon as you change it.</p>}
          {list.error && <LoadError message={list.error} onRetry={list.reload} />}
          {list.loading && !foiaItems.length ? (
            <LoadingSkeleton variant="table" label="Loading requests…" />
          ) : !foiaItems.length ? !list.error && (
            <p className="muted mb-0">No FOIA / public data requests submitted yet.</p>
          ) : (
            <>
            <div role="region" tabIndex={0} aria-label="Public Records / FOIA Requests" className="scroll-x">
            <DataTable aria-label="Public Records / FOIA Requests">
              <thead>
                <tr>
                  <th scope="col">Request #</th>
                  <th scope="col">Requester</th>
                  <th scope="col">Subject</th>
                  <th scope="col">Due Date</th>
                  <th scope="col">Fulfillment File</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {pg.pageItems.map((fr: FoiaRequest) => (
                  <tr key={fr.id}>
                    <td><strong>{fr.request_number}</strong></td>
                    <td>{fr.requester_name || 'No name given'}<div className="muted small-text">{[fr.requester_email, fr.requester_phone].filter(Boolean).join(' · ') || 'No contact details'}</div></td>
                    <td>{fr.subject}{fr.description && <div className="muted small-text">{fr.description}</div>}</td>
                    <td>{formatDateOnly(fr.due_date, '—')}</td>
                    <td>
                      {fr.fulfillment_filename && (
                        <div className="small-text">
                          <a href={`/api/records/requests/${fr.id}/fulfillment-file`} target="_blank" rel="noreferrer">{fr.fulfillment_filename}<span className="sr-only"> (opens in new tab)</span></a>
                        </div>
                      )}
                      {canManage && (
                        <label className="btn sm">
                          {fr.fulfillment_filename ? 'Replace' : 'Upload Packet'}<span className="sr-only"> for {fr.request_number}</span>
                          <input
                            type="file"
                            className="sr-only"
                            onChange={async (e) => {
                              const input = e.target;
                              const f = input.files?.[0];
                              if (!f) return;
                              if (!(await confirmFileToSend(f))) {
                                input.value = '';
                                return;
                              }
                              const fd = new FormData();
                              fd.append('file', f);
                              try {
                                const updated = await api<FoiaRequest>(`/api/records/requests/${fr.id}/fulfillment-file`, { method: 'POST', body: fd });
                                setFoiaItems((prev) => prev.map((x) => (x.id === fr.id ? updated : x)));
                                showToast('Fulfillment packet uploaded', 'ok');
                              } finally {
                                input.value = '';
                              }
                            }}
                          />
                        </label>
                      )}
                    </td>
                    <td>
                      <select
                        className="input inline-select"
                        aria-label={`Status for FOIA request ${fr.request_number || fr.id}`}
                        value={fr.status}
                        disabled={!canManage}
                        aria-describedby={canManage ? 'foia-autosave-hint' : undefined}
                        onChange={async (e) => {
                          const status = e.target.value;
                          if (status === 'denied' && !(fr.response_notes || '').trim() && !(await confirmAction({
                            title: `Deny ${fr.request_number} without a reason?`,
                            message: 'The requester sees your Response Notes when they check the request, and there are none yet. To give a reason, go back, select Edit and write it first.',
                            confirmLabel: 'Deny Without a Reason',
                            cancelLabel: 'Go Back',
                          }))) return;
                          const updated = await api<FoiaRequest>(`/api/records/requests/${fr.id}`, {
                            method: 'PATCH',
                            body: JSON.stringify({ status }),
                          });
                          setFoiaItems((prev) => prev.map((x) => (x.id === fr.id ? updated : x)));
                          showToast('FOIA request updated', 'ok');
                        }}
                      >
                        <option value="submitted">Submitted</option>
                        <option value="in_review">In Review</option>
                        <option value="ready">Ready for Pickup</option>
                        <option value="fulfilled">Fulfilled</option>
                        <option value="denied">Denied / Exempt</option>
                      </select>
                      {canManage && (
                        <RowActions label={`More actions for FOIA request ${fr.request_number}`}>
                          <button
                            type="button"
                            className="btn sm"
                            aria-label={`Edit FOIA request ${fr.request_number}`}
                            onClick={() => setEditingFoia({
                              id: fr.id,
                              request_number: fr.request_number,
                              assigned_to: fr.assigned_to || '',
                              due_date: fr.due_date || '',
                              fee_estimate: fr.fee_estimate || '',
                              response_notes: fr.response_notes || '',
                            })}
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            className="btn sm danger"
                            aria-label={`Delete FOIA request ${fr.request_number}`}
                            onClick={async () => {
                              if (!(await confirmAction(`Delete ${fr.request_number}?`))) return;
                              await api(`/api/records/requests/${fr.id}`, { method: 'DELETE' });
                              setFoiaItems((prev) => prev.filter((x) => x.id !== fr.id));
                              showToast('FOIA request deleted', 'ok');
                            }}
                          >
                            Delete
                          </button>
                        </RowActions>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            </div>
            <Pagination
              page={pg.page}
              totalPages={pg.totalPages}
              totalItems={pg.totalItems}
              pageSize={pg.pageSize}
              onPageChange={pg.setPage}
              onPageSizeChange={pg.setPageSize}
              more={list}
            />
            </>
          )}
        </div>
  );
}
