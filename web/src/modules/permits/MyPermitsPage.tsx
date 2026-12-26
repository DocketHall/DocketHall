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

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { api, formatMoney, formatDateOnly } from '../../core/api.js';
import DataTable from '../../core/DataTable.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { safeHttpUrl } from '../../core/safeUrl.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import PermitDetailWorkspace from './PermitDetailWorkspace.jsx';
import { buildPermitPaymentUrl, payableAmount } from '../../core/paymentUrl.js';
import { UNPAYABLE_STATUSES } from './statuses.js';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { useLoad } from '../../core/useLoad.js';
import RowActions from '../../core/RowActions.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import { guardNavigation } from '../../core/unsavedChanges.js';
import RequestAccessibleVersionButton from '../../core/RequestAccessibleVersionButton.jsx';
import { hasPermission } from '../../core/roles.js';
import type { Me, PermitDetail, PortalSettings, ShowToast } from './detailTypes.js';

interface MyPermitsPageProps {
  modulesMeta?: { id: string; features?: { inspections?: boolean } | null }[];
  onNavigate: (to: string) => void;
  initialId?: number | null;
  me?: Me | null;
}

export function permitExpiryInfo(expiresAt: string | null | undefined) {
  if (!expiresAt) return null;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const exp = new Date(`${expiresAt}T00:00:00`);
  if (Number.isNaN(exp.getTime())) return null;
  const diffDays = Math.ceil((exp.getTime() - today.getTime()) / (1000 * 60 * 60 * 24));
  if (diffDays < 0) return { label: `Expired (${formatDateOnly(expiresAt)})`, cls: 'badge disabled' };
  if (diffDays <= 30) return { label: `Expires in ${diffDays}d (${formatDateOnly(expiresAt)})`, cls: 'badge draft' };
  return { label: `Expires ${formatDateOnly(expiresAt)}`, cls: 'muted' };
}

interface PaymentInfo { instructions: string; url: string }

function PaymentNotice({ paymentInfo }: { paymentInfo: PaymentInfo }) {
  return (
    <div className="card surface">
      <div className="between">
        <div>
          <strong>Payment Information:</strong>{' '}
          <span className="muted">{paymentInfo.instructions}</span>
        </div>
        {safeHttpUrl(paymentInfo.url) && (
          <a className="btn sm primary" href={safeHttpUrl(paymentInfo.url)} target="_blank" rel="noreferrer">
            Pay Online
          <span className="sr-only"> (opens in new tab)</span></a>
        )}
      </div>
    </div>
  );
}

/** What the actions of a row need from the page. */
interface RowContext {
  paymentUrl: string;
  renewingId: number | null;
  setRenewingId: (id: number | null) => void;
  openPermit: (id: number) => void;
  onNavigate: (to: string) => void;
  showToast: ShowToast;
  loadPermits: () => Promise<void>;
  me?: Me | null;
}

const isRenewable = (p: PermitDetail) => Boolean(p.permit_kind === 'annual_license' || p.expires_at) && (p.status === 'issued' || p.status === 'closed');

/** After a revoked renewal the server refuses the applicant, so only staff are offered another one. */
const renewalBlocked = (p: PermitDetail, me?: Me | null) => Boolean(p.renewal_revoked) && !hasPermission(me, 'permits.manage');

// These two return fragments and are not components: RowActions reads the buttons themselves.
function draftActions(p: PermitDetail, { openPermit, onNavigate, showToast, loadPermits }: RowContext) {
  return (
    <>
      <button
        type="button"
        className="btn sm primary"
        aria-label={`Resume Draft permit ${p.permit_number}`}
        onClick={() => {
          sessionStorage.setItem('dockethall_permit_draft_id', String(p.id));
          onNavigate('#permits-apply');
        }}
      >
        Resume Draft
      </button>
      <button
        type="button"
        className="btn sm"
        aria-label={`Open permit ${p.permit_number}`}
        onClick={() => openPermit(p.id)}
      >
        Open
      </button>
      <button
        type="button"
        className="btn sm danger"
        aria-label={`Delete draft permit ${p.permit_number}`}
        onClick={async () => {
          if (!(await confirmAction({ message: `Delete draft ${p.permit_number}? Its answers and documents are deleted permanently.`, confirmLabel: 'Delete', danger: true }))) return;
          await api(`/api/permits/${p.id}`, { method: 'DELETE' });
          showToast(`Draft ${p.permit_number} deleted`, 'ok');
          await loadPermits();
        }}
      >
        Delete
      </button>
    </>
  );
}

function submittedActions(p: PermitDetail, { paymentUrl, renewingId, setRenewingId, openPermit, showToast, loadPermits, me }: RowContext) {
  return (
    <>
      <button type="button" className="btn sm primary" aria-label={`Open permit ${p.permit_number}`} onClick={() => openPermit(p.id)}>Open</button>
      <a className="btn sm" aria-label={`PDF for permit ${p.permit_number} (opens in new tab)`} href={`/api/permits/${p.id}/pdf`} target="_blank" rel="noreferrer">PDF<span className="sr-only"> (opens in new tab)</span></a>
      {safeHttpUrl(paymentUrl) && !UNPAYABLE_STATUSES.includes(p.status) && payableAmount(p) && (
        <a
          className="btn sm"
          aria-label={`Pay for permit ${p.permit_number} (opens in new tab)`}
          href={buildPermitPaymentUrl(paymentUrl, p)}
          target="_blank"
          rel="noreferrer"
        >
          Pay
        <span className="sr-only"> (opens in new tab)</span></a>
      )}
      {isRenewable(p) && !renewalBlocked(p, me) && (
        <BusyButton
          type="button"
          className="btn sm"
          aria-label={`Renew permit ${p.permit_number}`}
          unavailable={renewingId === p.id}
          onClick={async () => {
            setRenewingId(p.id);
            try {
              const renewed = await api<PermitDetail>(`/api/permits/${p.id}/renew`, { method: 'POST' });
              showToast(`Renewal ${renewed.permit_number} submitted`, 'ok');
              await loadPermits();
              openPermit(renewed.id);
            } finally {
              setRenewingId(null);
            }
          }}
        >
          Renew
        </BusyButton>
      )}
    </>
  );
}

/** Statuses in which a missing document still holds the application. */
const AWAITING_DOCUMENTS = ['draft', 'submitted', 'under_review', 'needs_info', 'approved'];

/** What the applicant still owes the city, in documents and money. */
function Outstanding({ p }: { p: PermitDetail }) {
  const missing = AWAITING_DOCUMENTS.includes(p.status) ? p.missing_documents || [] : [];
  const cents = UNPAYABLE_STATUSES.includes(p.status)
    ? 0
    : Number(p.fee_summary?.balance_due_cents || 0) + Number(p.fee_summary?.escrow_due_cents || 0);
  return (
    <>
      {missing.length > 0 && <div className="gap-above-sm small-text">Missing documents: {missing.join(', ')}</div>}
      {cents > 0 && <div className="gap-above-sm small-text">Amount due: {formatMoney(cents / 100)}</div>}
    </>
  );
}

function PermitRow({ p, me, context }: { p: PermitDetail; me: Me | null; context: RowContext }) {
  const { openPermit } = context;
  return (
    <tr>
      <td>
        <button type="button" className="link-btn" onClick={() => openPermit(p.id)}>
          {p.permit_number}
        </button>
      </td>
      <td>{p.parcel_id || '—'}</td>
      <td>{p.suite_name || '—'}</td>
      <td>{p.property_address}</td>
      <td>{p.permit_type_name}</td>
      <td>{p.permit_use_name}</td>
      <td>
        <StatusBadge status={p.status} />
        {(() => {
          const exp = permitExpiryInfo(p.expires_at);
          return exp && exp.cls !== 'muted'
            ? <div className="gap-above-sm"><span className={exp.cls}>{exp.label}</span></div>
            : null;
        })()}
        <Outstanding p={p} />
        {isRenewable(p) && renewalBlocked(p, me) && <div className="gap-above-sm muted small-text">To renew, contact City Hall.</div>}
      </td>
      <td>
        <RowActions label={`More actions for permit ${p.permit_number}`}>
          {p.status === 'draft' ? draftActions(p, context) : submittedActions(p, context)}
        </RowActions>
        {p.status !== 'draft' && (
          <RequestAccessibleVersionButton documentTitle={`Permit ${p.permit_number}`} documentUrl={`/api/permits/${p.id}/pdf`} me={me} />
        )}
      </td>
    </tr>
  );
}

export default function MyPermitsPage({ modulesMeta = [], onNavigate, initialId = null, me = null }: MyPermitsPageProps) {
  const keepRef = useKeepFocus();
  const permitsMod = Array.isArray(modulesMeta) ? modulesMeta.find((m) => m.id === 'permits') : null;
  const inspectionsEnabled = permitsMod?.features ? permitsMod.features.inspections !== false : true;
  const [permits, setPermits] = useState<PermitDetail[]>([]);
  const pg = usePagination(permits, 25);
  const [selectedId, setSelectedId] = useState(initialId || null);
  const [renewingId, setRenewingId] = useState<number | null>(null);
  const [paymentInfo, setPaymentInfo] = useState({ instructions: '', url: '' });
  const showToast = useToast();

  useEffect(() => {
    setSelectedId(initialId || null);
  }, [initialId]);

  const openPermit = useCallback((id: number | null) => {
    setSelectedId(id || null);
    onNavigate?.(id ? `my-permits/${id}` : 'my-permits');
  }, [onNavigate]);

  const loadPermits = useCallback(async () => {
    const [list, cat] = await Promise.all([
      fetchAllPages<PermitDetail>('/api/permits/mine', { firstPageBare: true }),
      api<{ settings?: Partial<PortalSettings> }>('/api/permits/public/catalog')
        .catch((): { settings: Partial<PortalSettings> } => ({ settings: {} })),
    ]);
    setPermits(Array.isArray(list) ? list : []);
    setPaymentInfo({
      instructions: cat.settings?.payment_instructions || '',
      url: cat.settings?.payment_url || '',
    });
  }, []);

  const { loading, loadError, reload: refresh } = useLoad(loadPermits, 'Your permits could not be loaded.', { quiet: true });
  const loaded = !loading;

  useEffect(() => {
    window.addEventListener('dockethall:payment-verified', refresh);
    return () => window.removeEventListener('dockethall:payment-verified', refresh);
  }, [refresh]);

  const selectedPermit = useMemo(
    () => permits.find(p => p.id === selectedId) || null,
    [permits, selectedId],
  );
  // Returns focus to the row that was opened when the detail view closes.
  useViewFocus(selectedPermit?.id);

  const context: RowContext = {
    paymentUrl: paymentInfo.url, renewingId, setRenewingId, openPermit, onNavigate, showToast, loadPermits, me,
  };

  if (selectedPermit) {
    return (
      <section ref={keepRef} id="section-my-permits">
        <PermitDetailWorkspace
          permit={selectedPermit}
          me={me}
          isManager={false}
          inspectionsEnabled={inspectionsEnabled}
          onUpdated={(updated) => setPermits(prev => prev.map(x => (x.id === updated.id ? updated : x)))}
          onBack={() => guardNavigation(() => openPermit(null))}
        />
      </section>
    );
  }

  return (
    <section ref={keepRef} id="section-my-permits">
      <div className="between gap-below">
        <h1 className="flush">My Permits</h1>
        <button type="button" className="btn primary" onClick={() => onNavigate('#permits-apply')}>
          + Apply for Permit
        </button>
      </div>

      {paymentInfo.instructions && <PaymentNotice paymentInfo={paymentInfo} />}

      {loadError && (
        <div className="card error-msg" role="alert">
          {loadError} <button type="button" className="btn sm" onClick={refresh}>Try Again</button>
        </div>
      )}
      {!loaded ? (
        <div className="card muted" role="status">Loading your permits…</div>
      ) : !permits.length ? !loadError && (
        <div className="card muted">
          You have not submitted any permit applications yet.
        </div>
      ) : (
        <div className="card">
          <h2>My Permits</h2>
          <div role="region" tabIndex={0} aria-label="My Permits" className="scroll-x">
          <DataTable aria-label="My Permits">
            <thead>
              <tr>
                <th scope="col">Application / Permit #</th>
                <th scope="col">Parcel #</th>
                <th scope="col">Unit ID</th>
                <th scope="col">Location</th>
                <th scope="col">Permit Type</th>
                <th scope="col">Permit Use</th>
                <th scope="col">Status</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {pg.pageItems.map(p => (
                <PermitRow key={p.id} p={p} me={me} context={context} />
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
        </div>
      )}
    </section>
  );
}
