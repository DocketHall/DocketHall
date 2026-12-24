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
import { LoadMore } from '../../core/LoadMore.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import BusyButton from '../../core/BusyButton.jsx';
import RowActions from '../../core/RowActions.jsx';

export default function FoiaRequestsTab({ list, canManage, setEditingFoia, showToast }) {
  const { items: foiaItems, setItems: setFoiaItems } = list;
  const pg = usePagination(foiaItems, 25);
  const [exporting, setExporting] = useState(false);

  async function exportCsv() {
    setExporting(true);
    try {
      const all = await fetchAllPages('/api/records/requests', { maxPages: Infinity });
      downloadCsv('foia-requests.csv', [
        ['Request #', 'Requester', 'Email', 'Subject', 'Assigned To', 'Due Date', 'Status', 'Phone'],
        ...all.map((f) => [f.request_number, f.requester_name, f.requester_email, f.subject, f.assigned_to, f.due_date, f.status, f.requester_phone]),
      ]);
    } catch (err) {
      showToast(err.message || 'The export failed', 'error');
    } finally {
      setExporting(false);
    }
  }

  return (
        <div className="card">
          <div className="between" style={{ marginBottom: '.65rem' }}>
            <h2 style={{ margin: 0 }}>Public Records / FOIA Requests ({foiaItems.length}{list.hasMore ? '+' : ''})</h2>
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
            <div role="region" tabIndex={0} aria-label="Public Records / FOIA Requests" style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Public Records / FOIA Requests" className="border-collapse">
              <thead>
                <tr style={{ textAlign: 'left', borderBottom: '1px solid var(--cd-gray-200)' }}>
                  <th scope="col" style={{ padding: 6 }}>Request #</th>
                  <th scope="col" style={{ padding: 6 }}>Requester</th>
                  <th scope="col" style={{ padding: 6 }}>Subject</th>
                  <th scope="col" style={{ padding: 6 }}>Due Date</th>
                  <th scope="col" style={{ padding: 6 }}>Fulfillment File</th>
                  <th scope="col" style={{ padding: 6 }}>Status</th>
                </tr>
              </thead>
              <tbody>
                {pg.pageItems.map((fr) => (
                  <tr key={fr.id} style={{ borderBottom: '1px solid var(--cd-gray-100)' }}>
                    <td style={{ padding: 6 }}><strong>{fr.request_number}</strong></td>
                    <td style={{ padding: 6 }}>{fr.requester_name || 'No name given'}<div className="muted" style={{ fontSize: '.6875rem' }}>{[fr.requester_email, fr.requester_phone].filter(Boolean).join(' · ') || 'No contact details'}</div></td>
                    <td style={{ padding: 6 }}>{fr.subject}{fr.description && <div className="muted" style={{ fontSize: '.6875rem' }}>{fr.description}</div>}</td>
                    <td style={{ padding: 6 }}>{formatDateOnly(fr.due_date, '—')}</td>
                    <td style={{ padding: 6 }}>
                      {fr.fulfillment_filename && (
                        <div style={{ fontSize: '.6875rem', marginBottom: 3 }}>
                          <a href={`/api/records/requests/${fr.id}/fulfillment-file`} target="_blank" rel="noreferrer">{fr.fulfillment_filename}<span className="sr-only"> (opens in new tab)</span></a>
                        </div>
                      )}
                      {canManage && (
                        <label className="btn sm" style={{ cursor: 'pointer' }}>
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
                    <td style={{ padding: 6 }}>
                      <select
                        className="input"
                        aria-label={`Status for FOIA request ${fr.request_number || fr.id}`}
                        style={{ width: 'auto' }}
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
                          const updated = await api(`/api/records/requests/${fr.id}`, {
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
            />
            <LoadMore list={list} noun="requests" />
            </>
          )}
        </div>
  );
}
