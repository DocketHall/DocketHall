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
import { LoadMore } from './shared/ListStatus.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import BusyButton from '../../core/BusyButton.jsx';

export default function FoiaRequestsTab({ list, canManage, setEditingFoia, showToast }) {
  const { items: foiaItems, setItems: setFoiaItems } = list;
  const pg = usePagination(foiaItems, 25);
  const [exporting, setExporting] = useState(false);

  async function exportCsv() {
    setExporting(true);
    try {
      const all = await fetchAllPages('/api/records/requests', { maxPages: Infinity });
      downloadCsv('foia-requests.csv', [
        ['Request #', 'Requester', 'Email', 'Subject', 'Assigned To', 'Due Date', 'Status'],
        ...all.map((f) => [f.request_number, f.requester_name, f.requester_email, f.subject, f.assigned_to, f.due_date, f.status]),
      ]);
    } catch (err) {
      showToast(err.message || 'The export failed', 'error');
    } finally {
      setExporting(false);
    }
  }

  return (
        <div className="card">
          <div className="between u-margin-bottom-0p65rem">
            <h2 className="u-margin-0">Public Records / FOIA Requests ({foiaItems.length}{list.hasMore ? '+' : ''})</h2>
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
            <div role="region" tabIndex={0} aria-label="Public Records / FOIA Requests" className="u-overflow-x-auto">
            <DataTable aria-label="Public Records / FOIA Requests" className="border-collapse">
              <thead>
                <tr className="u-text-align-left u-border-bottom-1px-solid-gray-200">
                  <th scope="col" className="u-padding-6px">Request #</th>
                  <th scope="col" className="u-padding-6px">Requester</th>
                  <th scope="col" className="u-padding-6px">Subject</th>
                  <th scope="col" className="u-padding-6px">Due Date</th>
                  <th scope="col" className="u-padding-6px">Fulfillment File</th>
                  <th scope="col" className="u-padding-6px">Status</th>
                </tr>
              </thead>
              <tbody>
                {pg.pageItems.map((fr) => (
                  <tr key={fr.id} className="u-border-bottom-1px-solid-gray-100">
                    <td className="u-padding-6px"><strong>{fr.request_number}</strong></td>
                    <td className="u-padding-6px">{fr.requester_name}<div className="muted u-font-size-11px">{fr.requester_email || fr.requester_phone}</div></td>
                    <td className="u-padding-6px">{fr.subject}{fr.description && <div className="muted u-font-size-11px">{fr.description}</div>}</td>
                    <td className="u-padding-6px">{formatDateOnly(fr.due_date, '—')}</td>
                    <td className="u-padding-6px">
                      {fr.fulfillment_filename && (
                        <div className="u-font-size-11px u-margin-bottom-3px">
                          <a href={`/api/records/requests/${fr.id}/fulfillment-file`} target="_blank" rel="noreferrer">{fr.fulfillment_filename}<span className="sr-only"> (opens in new tab)</span></a>
                        </div>
                      )}
                      {canManage && (
                        <label className="btn sm u-cursor-pointer">
                          {fr.fulfillment_filename ? 'Replace' : 'Upload Packet'}
                          <input
                            type="file"
                            className="sr-only"
                            onChange={async (e) => {
                              const input = e.target;
                              const f = input.files?.[0];
                              if (!f) return;
                              const fd = new FormData();
                              fd.append('file', f);
                              try {
                                const updated = await api(`/api/records/requests/${fr.id}/fulfillment-file`, { method: 'POST', body: fd });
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
                    <td className="u-padding-6px">
                      <select
                        className="input u-width-auto"
                        aria-label={`Status for FOIA request ${fr.request_number || fr.id}`}
                        value={fr.status}
                        disabled={!canManage}
                        aria-describedby={canManage ? 'foia-autosave-hint' : undefined}
                        onChange={async (e) => {
                          const updated = await api(`/api/records/requests/${fr.id}`, {
                            method: 'PATCH',
                            body: JSON.stringify({ status: e.target.value }),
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
                        <div className="actions u-margin-top-4px">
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
                        </div>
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
            />
            <LoadMore list={list} noun="requests" />
            </>
          )}
        </div>
  );
}
