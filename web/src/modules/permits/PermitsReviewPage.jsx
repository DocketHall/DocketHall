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

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { api, formatDate, formatDateOnly } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { useUrlItemId } from '../../core/useUrlTab.js';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import { permitExpiryInfo } from './MyPermitsPage.jsx';
import PermitDetailWorkspace from './PermitDetailWorkspace.jsx';
import { outstandingReviewTags } from './tabs/PermitWorkflowTab.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import FormError from '../../core/FormError.jsx';
import RowActions from '../../core/RowActions.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';

/** Statuses where the city has something to do; keep in step with _QUEUE_FILTER_SQL in routes.py. */
const NEEDS_ACTION = ['submitted', 'under_review', 'approved'];

export default function PermitsReviewPage({ me = null, modulesMeta = [], onNavigate, initialId = null }) {
  const keepRef = useKeepFocus();
  const [parcelError, setParcelError] = useState(null);
  const permitsMod = Array.isArray(modulesMeta) ? modulesMeta.find((m) => m.id === 'permits') : null;
  const inspectionsEnabled = permitsMod?.features ? permitsMod.features.inspections !== false : true;
  const [permits, setPermits] = useState([]);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [busy, setBusy] = useState(false);
  const parcelSeqRef = useRef(0);
  const [selectedId, setSelectedId] = /** @type {[number | null, (nextId: number | null, options?: { skipUrl?: boolean, guard?: boolean }) => void]} */ (useUrlItemId('permits-review', initialId));
  const [statusFilter, setStatusFilter] = useState('needs_action');
  const [search, setSearch] = useState('');
  const [showParcels, setShowParcels] = useState(false);
  const [showInspQueue, setShowInspQueue] = useState(false);
  const [inspQueue, setInspQueue] = useState(null); // null until read
  const [parcels, setParcels] = useState(null); // null until read
  const [parcelQuery, setParcelQuery] = useState('');
  const [newParcel, setNewParcel] = useState({
    parcel_id: '', address: '', building_name: '', suite_name: '', owner_name: '', zoning_district: '', latitude: '', longitude: '',
  });
  const showToast = useToast();

  const loadAll = useCallback(async () => {
    try {
      const list = await fetchAllPages('/api/permits', { firstPageBare: true });
      setPermits(Array.isArray(list) ? list : []);
      setLoaded(true);
      setLoadError('');
    } catch (err) {
      setLoadError(err.message || 'Permits could not be loaded.');
    }
  }, []);

  const loadParcels = useCallback(async (q = '') => {
    const seq = ++parcelSeqRef.current;
    const list = await api(`/api/permits/parcels?q=${encodeURIComponent(q)}`);
    if (seq === parcelSeqRef.current) setParcels(Array.isArray(list) ? list : []);
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    const onAiAction = () => loadAll();
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadAll]);

  useEffect(() => {
    if (showParcels) loadParcels(parcelQuery).catch((e) => showToast(e.message, 'error'));
  }, [showParcels, parcelQuery, loadParcels, showToast]);

  useEffect(() => {
    if (showInspQueue) {
      fetchAllPages('/api/permits/inspections/queue?result=scheduled', { firstPageBare: true })
        .then((rows) => setInspQueue(Array.isArray(rows) ? rows : []))
        .catch((e) => showToast(e.message, 'error'));
    }
  }, [showInspQueue, showToast]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const rows = permits.filter(p => {
      if (statusFilter === 'expiring') {
        const exp = permitExpiryInfo(p.expires_at);
        if (!exp || exp.cls === 'muted') return false;
      } else if (statusFilter === 'statutory_clock') {
        if (!p.statutory_clock?.started) return false;
      } else if (statusFilter === 'annual_license') {
        if (p.permit_kind !== 'annual_license') return false;
      } else if (statusFilter === 'waiting_on_me') {
        const uname = me?.username || '';
        const tags = outstandingReviewTags(p);
        const matchesStep = uname && tags.some((t) => t.assignedTo === uname);
        const matchesAssigned = uname && p.assigned_to === uname && !['approved', 'issued', 'denied', 'closed'].includes(p.status);
        if (!matchesStep && !matchesAssigned) return false;
      } else if (statusFilter === 'needs_action') {
        if (!NEEDS_ACTION.includes(p.status)) return false;
      } else if (statusFilter === 'outstanding_review') {
        if (outstandingReviewTags(p).length === 0) return false;
      } else if (statusFilter !== 'all' && p.status !== statusFilter) {
        return false;
      }
      if (q) {
        const hay = `${p.permit_number} ${p.permit_type_name} ${p.permit_use_name} ${p.applicant_name} ${p.property_address} ${p.parcel_id}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    // The server lists newest first; work is done oldest first.
    return ['needs_action', 'waiting_on_me'].includes(statusFilter) ? rows.reverse() : rows;
  }, [permits, statusFilter, search, me]);
  const pg = usePagination(filtered, 25);

  const feeTotals = useMemo(() => {
    let total = 0;
    let paid = 0;
    let unpaid = 0;
    for (const { fee_summary: s } of filtered) {
      total += (Number(s?.fees_assessed_cents) || 0) / 100;
      paid += (Number(s?.payments_cents) || 0) / 100;
      unpaid += (Number(s?.balance_due_cents) || 0) / 100;
    }
    const fmt = (v) => v.toLocaleString(undefined, { style: 'currency', currency: 'USD' });
    return { total: fmt(total), paid: fmt(paid), unpaid: fmt(unpaid) };
  }, [filtered]);

  const exportUrl = `/api/permits/export.csv?status=${encodeURIComponent(statusFilter)}&q=${encodeURIComponent(search.trim())}`;

  const selectedPermit = useMemo(
    () => permits.find(p => p.id === selectedId) || null,
    [permits, selectedId],
  );
  // Returns focus to the row that was opened when the detail view closes.
  useViewFocus(selectedPermit?.id);

  if (selectedPermit) {
    return (
      <section ref={keepRef} id="section-permits-review">
        <PermitDetailWorkspace
          permit={selectedPermit}
          isManager
          inspectionsEnabled={inspectionsEnabled}
          onUpdated={(updated) => setPermits(prev => prev.map(x => (x.id === updated.id ? updated : x)))}
          onDeleted={(gone) => {
            setSelectedId(null, { guard: false });
            setPermits(prev => prev.filter(x => x.id !== gone.id));
          }}
          onBack={() => setSelectedId(null)}
        />
      </section>
    );
  }

  return (
    <section ref={keepRef} id="section-permits-review">
      <div className="between" style={{ marginBottom: '1rem' }}>
        <h1 style={{ margin: 0 }}>Permit Review Queue</h1>
        <div className="actions">
          {inspectionsEnabled && (
            <button type="button" className="btn sm" aria-expanded={showInspQueue} onClick={() => setShowInspQueue(v => !v)}>
              {showInspQueue ? 'Hide Inspection Queue' : 'Daily Inspection Queue'}
            </button>
          )}
          <button type="button" className="btn sm" aria-expanded={showParcels} onClick={() => setShowParcels(v => !v)}>
            {showParcels ? 'Hide Parcel Directory' : 'Parcel Directory'}
          </button>
          <button type="button" className="btn sm primary" onClick={() => onNavigate('#permits-apply')}>
            + Add Permit
          </button>
        </div>
      </div>

      {showInspQueue && (
        <div className="card">
          <h2>Daily Inspection Queue (Scheduled)</h2>
          {!inspQueue ? (
            <p role="status" className="muted">Loading scheduled inspections…</p>
          ) : !inspQueue.length ? (
            <EmptyState>No scheduled inspections in the queue.</EmptyState>
          ) : (
            <div role="region" tabIndex={0} aria-label="Daily Inspection Queue (Scheduled)" style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Daily Inspection Queue (Scheduled)">
              <thead>
                <tr>
                  <th scope="col">Date &amp; Window</th>
                  <th scope="col">Permit # &amp; Address</th>
                  <th scope="col">Inspection Type</th>
                  <th scope="col">Inspector</th>
                  <th scope="col">Checklist</th>
                  <th scope="col">Open</th>
                </tr>
              </thead>
              <tbody>
                {inspQueue.map((iq) => {
                  const cl = Array.isArray(iq.checklist) ? iq.checklist : [];
                  const done = cl.filter((c) => c.status === 'pass' || c.status === 'na').length;
                  return (
                    <tr key={iq.id}>
                      <td>
                        <strong>{formatDateOnly(iq.scheduled_date, 'TBD')}</strong>
                        {iq.requested_window && <div className="muted" style={{ fontSize: '.78rem' }}>{iq.requested_window}</div>}
                      </td>
                      <td>
                        <strong>{iq.permit_number}</strong>
                        <div className="muted" style={{ fontSize: '.82rem' }}>{iq.property_address || '—'}</div>
                      </td>
                      <td>{iq.inspection_type}</td>
                      <td>{iq.inspector || 'Unassigned'}</td>
                      <td>{done}/{cl.length}</td>
                      <td>
                        <button type="button" className="btn sm" aria-label={`Open permit ${iq.permit_number}`} onClick={() => setSelectedId(iq.permit_id)}>
                          Open Permit
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </DataTable>
            </div>
          )}
        </div>
      )}

      {showParcels && (
        <div className="card">
          <h2>Parcel / Property Directory</h2>
          <form
            className="row"
            style={{ marginBottom: '.85rem', alignItems: 'flex-end' }}
            onSubmit={async (e) => {
              e.preventDefault();
              if (busy) return;
              setParcelError(null);
              // Blank fields are left out, so saving a parcel that already exists keeps its values.
              /** @type {Record<string, unknown>} */
              const body = Object.fromEntries(Object.entries(newParcel).filter(([, v]) => String(v).trim() !== ''));
              for (const k of ['latitude', 'longitude']) if (k in body) body[k] = Number(body[k]);
              setBusy(true);
              try {
                await api('/api/permits/parcels', { method: 'POST', body: JSON.stringify(body) });
              } catch (err) {
                setParcelError(err);
                return;
              } finally {
                setBusy(false);
              }
              setNewParcel({ parcel_id: '', address: '', building_name: '', suite_name: '', owner_name: '', zoning_district: '', latitude: '', longitude: '' });
              showToast('Parcel saved', 'ok');
              await loadParcels(parcelQuery);
            }}
          >
            <FormError error={parcelError} fields={{ parcel_id: 'permitsreviewpage-parcel-id', address: 'permitsreviewpage-address', owner_name: 'permitsreviewpage-owner-name', building_name: 'permitsreviewpage-building', suite_name: 'permitsreviewpage-suite-unit', zoning_district: 'permitsreviewpage-zoning', latitude: 'permitsreviewpage-lat', longitude: 'permitsreviewpage-lon' }} />
            <div className="field" style={{ minWidth: '140px' }}>
              <label htmlFor="permitsreviewpage-parcel-id">Parcel ID (required)</label>
              <input id="permitsreviewpage-parcel-id" required placeholder="e.g. 12-030-21" value={newParcel.parcel_id} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, parcel_id: value })); }} />
            </div>
            <div className="field" style={{ flex: 2, minWidth: '180px' }}>
              <label htmlFor="permitsreviewpage-address">Address</label>
              <input id="permitsreviewpage-address" placeholder="101 Main St" value={newParcel.address} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, address: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: '130px' }}>
              <label htmlFor="permitsreviewpage-owner-name">Owner Name</label>
              <input id="permitsreviewpage-owner-name" value={newParcel.owner_name} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, owner_name: value })); }} />
            </div>
            <div className="field" style={{ minWidth: '110px' }}>
              <label htmlFor="permitsreviewpage-building">Building</label>
              <input id="permitsreviewpage-building" value={newParcel.building_name} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, building_name: value })); }} />
            </div>
            <div className="field" style={{ minWidth: '90px' }}>
              <label htmlFor="permitsreviewpage-suite-unit">Suite/Unit</label>
              <input id="permitsreviewpage-suite-unit" value={newParcel.suite_name} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, suite_name: value })); }} />
            </div>
            <div className="field" style={{ minWidth: '120px' }}>
              <label htmlFor="permitsreviewpage-zoning">Zoning</label>
              <input id="permitsreviewpage-zoning" placeholder="e.g. R-1" value={newParcel.zoning_district} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, zoning_district: value })); }} />
            </div>
            <div className="field" style={{ width: '95px' }}>
              <label htmlFor="permitsreviewpage-lat">Lat</label>
              <input id="permitsreviewpage-lat" type="number" step="any" placeholder="45.0" value={newParcel.latitude} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, latitude: value })); }} />
            </div>
            <div className="field" style={{ width: '95px' }}>
              <label htmlFor="permitsreviewpage-lon">Lon</label>
              <input id="permitsreviewpage-lon" type="number" step="any" placeholder="-92.9" value={newParcel.longitude} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, longitude: value })); }} />
            </div>
            <BusyButton type="submit" className="btn sm primary" busy={busy}>Save Parcel</BusyButton>
          </form>
          <div className="field" style={{ maxWidth: '320px', marginBottom: '.6rem' }}>
            <label htmlFor="perm-parcel-search">Search parcels</label>
            <input id="perm-parcel-search" type="search" placeholder="Parcel ID, address or owner" value={parcelQuery} onChange={(e) => setParcelQuery(e.target.value)} />
          </div>
          {!parcels ? (
            <p role="status" className="muted">Loading parcels…</p>
          ) : !parcels.length ? (
            <EmptyState>{parcelQuery.trim() ? 'No saved parcels match.' : 'No saved parcels yet.'}</EmptyState>
          ) : (
            <div role="region" tabIndex={0} aria-label="Parcel Directory" style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Parcel Directory">
              <thead>
                <tr><th scope="col">Parcel ID</th><th scope="col">Address</th><th scope="col">Owner</th><th scope="col">Building / Unit</th><th scope="col">Actions</th></tr>
              </thead>
              <tbody>
                {parcels.map(pr => (
                  <tr key={pr.id}>
                    <td><strong>{pr.parcel_id}</strong></td>
                    <td>{pr.address || '—'}</td>
                    <td>{pr.owner_name || '—'}</td>
                    <td>{pr.building_name || '—'}{pr.suite_name ? ` / ${pr.suite_name}` : ''}</td>
                    <td>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete parcel ${pr.parcel_id}`}
                        onClick={async () => {
                          if (!(await confirmAction({ message: `Delete parcel ${pr.parcel_id} from the directory?`, confirmLabel: 'Delete', danger: true }))) return;
                          try {
                            await api(`/api/permits/parcels/${pr.id}`, { method: 'DELETE' });
                          } catch (err) {
                            if (err.status !== 409) throw err;
                            if (!(await confirmAction({ message: err.message, confirmLabel: 'Delete Parcel and Surveys', danger: true }))) return;
                            await api(`/api/permits/parcels/${pr.id}?delete_surveys=true`, { method: 'DELETE' });
                          }
                          await loadParcels(parcelQuery);
                        }}
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            </div>
          )}
        </div>
      )}

      <div className="card">
        <div className="row" style={{ alignItems: 'flex-end' }}>
          <div className="field" style={{ flex: 1, minWidth: '200px' }}>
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
            </select>
          </div>
          <a className="btn" href={exportUrl} download="permits_export.csv">Export CSV</a>
        </div>
        {loaded && (
          <div className="muted" style={{ fontSize: '.85rem', marginTop: '.6rem' }}>
            Showing <strong>{filtered.length}</strong> permit(s) · Assessed Fees: <strong>{feeTotals.total}</strong> (Paid: {feeTotals.paid} · Unpaid: {feeTotals.unpaid})
          </div>
        )}
      </div>

      <div className="card">
        {loadError ? (
          <div className="error-msg" role="alert">
            {loadError} <button type="button" className="btn sm" onClick={loadAll}>Try Again</button>
          </div>
        ) : !loaded ? (
          <LoadingSkeleton variant="table" label="Loading permits…" />
        ) : !filtered.length ? (
          <EmptyState>
            {statusFilter === 'needs_action' && !search.trim() ? 'No permits need city action.' : 'No matching permit applications.'}
            {statusFilter !== 'all' && permits.length > 0 && (
              <> <button type="button" className="btn sm" onClick={() => setStatusFilter('all')}>Search All Permits</button></>
            )}
          </EmptyState>
        ) : (
          <>
          <div role="region" tabIndex={0} aria-label="Permit Applications" style={{ overflowX: 'auto' }}>
          <DataTable aria-label="Permit Applications">
            <thead>
              <tr>
                <th scope="col">Permit #</th>
                <th scope="col">Permit Type / Use</th>
                <th scope="col">Applicant</th>
                <th scope="col">Location / Parcel</th>
                <th scope="col">Status</th>
                <th scope="col">Submitted</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {pg.pageItems.map(p => (
                <tr key={p.id}>
                  <td>
                    <button type="button" className="link-btn" onClick={() => setSelectedId(p.id)}>
                      {p.permit_number}
                    </button>
                  </td>
                  <td>
                    <div>
                      <strong>{p.permit_type_name}</strong>
                      {p.permit_kind === 'annual_license' && (
                        <> <span className="badge neutral" style={{ fontSize: '.72rem' }}>Annual License</span></>
                      )}
                    </div>
                    <div className="muted" style={{ fontSize: '.82rem' }}>{p.permit_use_name}</div>
                  </td>
                  <td>{p.applicant_name}</td>
                  <td>
                    <div>{p.property_address}</div>
                    {p.parcel_id && <div className="muted" style={{ fontSize: '.82rem' }}>Parcel: {p.parcel_id}</div>}
                  </td>
                  <td>
                    <StatusBadge status={p.status} />
                    {(p.missing_documents || []).length > 0 && ['submitted', 'under_review', 'needs_info'].includes(p.status) && (
                      <div style={{ marginTop: 4 }}><span className="badge draft">Missing: {p.missing_documents.join(', ')}</span></div>
                    )}
                    {outstandingReviewTags(p).map((t) => (
                      <div key={t.id} style={{ marginTop: 4 }}>
                        <span className="badge" style={{ background: 'var(--cd-blue-100)', color: 'var(--cd-blue-800)', fontWeight: 600 }} title={t.stepName}>
                          {t.label}
                        </span>
                      </div>
                    ))}
                    {(() => {
                      const exp = permitExpiryInfo(p.expires_at);
                      return exp && exp.cls !== 'muted'
                        ? <div style={{ marginTop: 4 }}><span className={exp.cls}>{exp.label}</span></div>
                        : null;
                    })()}
                  </td>
                  <td className="muted">{formatDate(p.created_at)}</td>
                  <td>
                    <RowActions label={`More actions for permit ${p.permit_number}`}>
                      <button type="button" className="btn sm primary" aria-label={`Manage permit ${p.permit_number}`} onClick={() => setSelectedId(p.id)}>Manage</button>
                      {(p.permit_kind === 'annual_license' || p.expires_at) && (p.status === 'issued' || p.status === 'closed') && (
                        <BusyButton
                          type="button"
                          className="btn sm"
                          aria-label={`Renew permit ${p.permit_number}`}
                          busy={busy}
                          onClick={async () => {
                            setBusy(true);
                            try {
                              const renewed = await api(`/api/permits/${p.id}/renew`, { method: 'POST' });
                              showToast(`Renewal ${renewed.permit_number} created`, 'ok');
                              await loadAll();
                              setSelectedId(renewed.id);
                            } finally {
                              setBusy(false);
                            }
                          }}
                        >
                          Renew
                        </BusyButton>
                      )}
                    </RowActions>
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
          </>
        )}
      </div>
    </section>
  );
}
