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
import { handleTabListKeyDown, tabAttrs, tabPanelAttrs } from './a11y.js';
import DataTable from './DataTable.jsx';
import LoadingSkeleton from './LoadingSkeleton.jsx';
import StatusBadge from './StatusBadge.jsx';
import { ROLE_LABELS, api, formatDate, formatDateOnly, formatTime12h } from './api.js';
import { BILL_STATUS_LABELS, OPEN_BILL_STATUSES, centsToAmount, remainingCents } from './billPayments.js';
import { changedFields } from './formFields.js';
import { useToast } from './toast.jsx';
import { useUrlTab } from './useUrlTab.js';
import { safeHttpUrl } from './safeUrl.js';
import ContractorProfileCard from '../modules/permits/ContractorProfileCard.jsx';
import { useFeature } from './features.js';
import { buildItemPaymentUrl } from '../modules/permits/paymentUrl.js';
import { saveKnownContact } from './contactPrefill.js';
import BusyButton from './BusyButton.jsx';
import FormError from './FormError.jsx';
import { usePageTitle } from './pageTitle.js';

const ACCOUNT_TABS = ['all', 'permits', 'contractor', 'complaints', 'reservations', 'records', 'bills', 'forms'];

const TOPIC_LABELS = {
  agendas: 'Meeting Agendas & Minutes',
  notices: 'Public Notices & News',
  bids: 'Bids, RFPs & Solicitations',
  jobs: 'Job Postings',
  calendar: 'City Calendar & Events',
  permits: 'Permits & Code Updates',
  records: 'Public Records',
};

function statusBadge(status) {
  return status ? <StatusBadge status={status} label={BILL_STATUS_LABELS[String(status).toLowerCase()]} /> : '—';
}

// The same rules checkout applies, so everything listed as unpaid can be paid.
const CLOSED_PERMIT_STATUSES = ['denied', 'withdrawn', 'expired', 'cancelled', 'revoked', 'closed'];

function hasPayableFee(feeText) {
  const m = String(feeText || '').replace(/,/g, '').match(/([0-9]+(?:\.[0-9]{1,2})?)/);
  return !!(m && parseFloat(m[1]) > 0);
}

export default function MyAccountPage({ me, onNavigate, initialTab = '' }) {
  const showToast = useToast();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const rentalsOn = useFeature('reservations', 'reservations');
  const foiaOn = useFeature('records', 'foia_requests');
  const contractorsOn = useFeature('licensing', 'contractors');
  const tabs = useMemo(() => ACCOUNT_TABS.filter(
    (t) => (t !== 'reservations' || rentalsOn) && (t !== 'records' || foiaOn) && (t !== 'contractor' || contractorsOn),
  ), [rentalsOn, foiaOn, contractorsOn]);
  const [tab, setTab] = useUrlTab('my-account', tabs, 'all', initialTab);
  usePageTitle({ reservations: 'Reservations', records: 'FOIA Requests', bills: 'Bills & Citations', forms: 'Forms & Alerts' }[tab]);
  const [firstNameInput, setFirstNameInput] = useState('');
  const [lastNameInput, setLastNameInput] = useState('');
  const [emailInput, setEmailInput] = useState('');
  const [savingProfile, setSavingProfile] = useState(false);
  const [sendingVerify, setSendingVerify] = useState(false);
  const [payingKey, setPayingKey] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api('/api/my-account/summary');
      setData(res);
      setLoadError('');
      setFirstNameInput(res?.user?.first_name || '');
      setLastNameInput(res?.user?.last_name || '');
      setEmailInput(res?.user?.email || '');
      const full = [res?.user?.first_name, res?.user?.last_name].filter(Boolean).join(' ');
      saveKnownContact({ name: full, email: res?.user?.email || '' });
    } catch (err) {
      setLoadError(err.message || 'Failed to load account summary');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    window.addEventListener('dockethall:payment-verified', load);
    return () => window.removeEventListener('dockethall:payment-verified', load);
  }, [load]);

  const unpaidItems = useMemo(() => {
    if (!data) return [];
    const items = [];
    for (const p of (data.permits || [])) {
      if (p.payment_status === 'unpaid' && !CLOSED_PERMIT_STATUSES.includes(p.status) && hasPayableFee(p.fee_amount)) {
        items.push({
          key: `permit-${p.id}`,
          item_type: 'permit',
          item_id: p.id,
          label: `Permit ${p.permit_number}`,
          detail: `${p.permit_type_name}${p.property_address ? ` — ${p.property_address}` : ''}`,
          fee_amount: p.fee_amount,
        });
      }
    }
    for (const r of ((rentalsOn && data.reservations) || [])) {
      if (r.payment_status === 'unpaid' && ['approved', 'confirmed'].includes(r.status) && hasPayableFee(r.fee_amount)) {
        items.push({
          key: `reservation-${r.id}`,
          item_type: 'reservation',
          item_id: r.id,
          label: `Reservation ${r.reservation_number}`,
          detail: `${r.facility_name} on ${formatDateOnly(r.event_date)}`,
          fee_amount: r.fee_amount,
        });
      }
    }
    for (const b of (data.bills || [])) {
      if (OPEN_BILL_STATUSES.includes(b.payment_status) && remainingCents(b) > 0) {
        items.push({
          key: `bill-${b.id}`,
          item_type: 'bill',
          item_id: b.id,
          bill_type: b.bill_type,
          reference_number: b.reference_number,
          label: `${b.bill_type.toUpperCase()} ${b.reference_number}`,
          detail: b.description || b.service_address || (b.account_number ? `Account ${b.account_number}` : ''),
          fee_amount: `$${centsToAmount(remainingCents(b))}`,
          service_address: b.service_address || '',
        });
      }
    }
    return items;
  }, [data, rentalsOn]);

  const handlePayOnline = async (item) => {
    setPayingKey(item.key);
    try {
      const res = await api('/api/payments/checkout', {
        method: 'POST',
        body: JSON.stringify({ item_type: item.item_type, item_id: item.item_id }),
      });
      const safeUrl = safeHttpUrl(res?.checkout_url);
      if (safeUrl) {
        window.location.assign(safeUrl);
      } else {
        showToast('Unable to start online checkout', 'error');
      }
    } catch (err) {
      showToast(err.message || 'Payment checkout failed', 'error');
    } finally {
      setPayingKey('');
    }
  };

  const [profileError, setProfileError] = useState(null);
  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setProfileError(null);
    setSavingProfile(true);
    try {
      const cleanFirst = firstNameInput.trim();
      const cleanLast = lastNameInput.trim();
      const cleanEmail = emailInput.trim();
      const changes = changedFields(
        { first_name: cleanFirst, last_name: cleanLast, email: cleanEmail },
        { first_name: data?.user?.first_name || '', last_name: data?.user?.last_name || '', email: data?.user?.email || '' },
      );
      if (!Object.keys(changes).length) {
        showToast('No changes to save', 'ok');
        return;
      }
      await api('/api/my-account/profile', {
        method: 'PUT',
        body: JSON.stringify(changes),
      });
      saveKnownContact({
        name: [cleanFirst, cleanLast].filter(Boolean).join(' '),
        email: cleanEmail,
      });
      window.dispatchEvent(new CustomEvent('dockethall:me-updated', {
        detail: { first_name: cleanFirst, last_name: cleanLast, email: cleanEmail },
      }));
      showToast('Profile updated', 'success');
      await load();
    } catch (err) {
      setProfileError(err);
    } finally {
      setSavingProfile(false);
    }
  };

  const handleRequestVerification = async () => {
    setSendingVerify(true);
    try {
      const res = await api('/api/my-account/verify-email/request', { method: 'POST' });
      showToast(res?.message || 'Verification email sent', 'success');
      if (res?.already_verified) {
        await load();
      }
    } catch (err) {
      showToast(err.message || 'Failed to send verification email', 'error');
    } finally {
      setSendingVerify(false);
    }
  };

  if (loading && !data) {
    return (
      <div className="card">
        <h1>My Account</h1>
        <LoadingSkeleton variant="table" label="Loading your activity…" />
      </div>
    );
  }

  if (!data) {
    return (
      <div className="card">
        <h1>My Account</h1>
        <div className="error-msg" role="alert">
          {loadError} <button type="button" className="btn sm" onClick={load}>Try again</button>
        </div>
      </div>
    );
  }

  const user = data?.user || me || {};
  const displayName = [user.first_name, user.last_name].filter(Boolean).join(' ');
  const counts = data?.counts || {};
  const enabled = new Set(data?.enabled_modules || []);
  const showRentals = enabled.has('reservations') && rentalsOn;
  const showFoia = enabled.has('records') && foiaOn;
  const showContractor = enabled.has('permits') && contractorsOn;
  const permits = data?.permits || [];
  const inspections = data?.inspections || [];
  const complaints = data?.complaints || [];
  const reservations = data?.reservations || [];
  const recordsRequests = data?.records_requests || [];
  const formSubmissions = data?.form_submissions || [];
  const subscriptions = data?.subscriptions || [];
  const bills = data?.bills || [];

  if (tab === 'contractor' && showContractor) {
    return (
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)', gap: '1rem' }}>
        <div>
          <h1 style={{ margin: 0 }}>Contractor Registration</h1>
          <p className="muted" style={{ margin: '.25rem 0 0' }}>
            Register your business, upload insurance/COI and bond documents, and keep your municipal license up to date.
          </p>
        </div>
        <ContractorProfileCard userEmail={user.email || ''} />
      </div>
    );
  }

  return (
    <div>
      {loadError && (
        <div className="error-msg" role="alert">
          {loadError} This page may be out of date. <button type="button" className="btn sm" onClick={load}>Try again</button>
        </div>
      )}
      <div className="page-header">
        <div className="page-header-text">
          <h1>My Account</h1>
          <div className="muted" style={{ fontSize: '.9rem', display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: '.4rem' }}>
            <span>
              Signed in as <strong>{displayName || user.username}</strong>
              {displayName && displayName !== user.username ? ` (${user.username})` : ''} ({ROLE_LABELS[user.role] || user.role})
            </span>
            {user.email ? (
              <>
                <span>&middot;</span>
                <span>{user.email}</span>
                <span
                  className="badge"
                  style={user.email_verified
                    ? { background: '#dcfce7', color: '#166534' }
                    : { background: '#fef3c7', color: '#92400e' }}
                >
                  {user.email_verified ? 'Verified' : 'Unverified'}
                </span>
              </>
            ) : (
              <>
                <span>&middot;</span>
                <em>No email on file</em>
              </>
            )}
          </div>
          {!user.email && (
            <div style={{ marginTop: '.4rem', fontSize: '.85rem', color: '#92400e', background: '#fef3c7', padding: '.35rem .6rem', borderRadius: '6px', display: 'inline-block' }}>
              Add your email address to automatically link your {[rentalsOn && 'facility reservations', foiaOn && 'FOIA requests', 'form submissions'].filter(Boolean).join(', ')}, and alert subscriptions.
            </div>
          )}
          {Boolean(user.email) && !user.email_verified && (
            <div style={{ marginTop: '.4rem', fontSize: '.85rem', color: '#92400e', background: '#fef3c7', padding: '.35rem .6rem', borderRadius: '6px', display: 'inline-block' }}>
              Verify <strong>{user.email}</strong> to link {['utility bills', rentalsOn && 'facility reservations', foiaOn && 'FOIA requests', 'form submissions'].filter(Boolean).join(', ')}, and Microsoft 365 SSO.
            </div>
          )}
        </div>
        <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
          {Boolean(user.email) && !user.email_verified && (
            <BusyButton
              type="button"
              className="btn sm primary"
              onClick={handleRequestVerification}
              busy={sendingVerify}
            >
              {sendingVerify ? 'Sending…' : 'Verify Email'}
            </BusyButton>
          )}
          <BusyButton type="button" className="btn sm" onClick={load} busy={loading}>
            Refresh
          </BusyButton>
        </div>
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0 }}>Profile</h2>
          <form onSubmit={handleSaveProfile} className="row" style={{ gap: '.5rem', alignItems: 'flex-end', flexWrap: 'wrap' }}>
            <FormError error={profileError} fields={{ first_name: 'my-account-first-name', last_name: 'my-account-last-name', email: 'my-account-email' }} />
            <div className="field" style={{ flex: 1, minWidth: 160, marginBottom: 0 }}>
              <label htmlFor="my-account-first-name">First Name</label>
              <input
                id="my-account-first-name"
                type="text"
                autoComplete="given-name"
                maxLength={100}
                value={firstNameInput}
                onChange={e => setFirstNameInput(e.target.value)}
                placeholder="Jane"
              />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 160, marginBottom: 0 }}>
              <label htmlFor="my-account-last-name">Last Name</label>
              <input
                id="my-account-last-name"
                type="text"
                autoComplete="family-name"
                maxLength={100}
                value={lastNameInput}
                onChange={e => setLastNameInput(e.target.value)}
                placeholder="Doe"
              />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 240, marginBottom: 0 }}>
              <label htmlFor="my-account-email">Email address</label>
              <input
                id="my-account-email"
                type="email"
                autoComplete="email"
                value={emailInput}
                onChange={e => setEmailInput(e.target.value)}
                placeholder="you@example.com"
              />
            </div>
            <BusyButton type="submit" className="btn primary" busy={savingProfile}>
              {savingProfile ? 'Saving…' : 'Save Profile'}
            </BusyButton>
          </form>
        </div>

      {unpaidItems.length > 0 && (
        <div className="card" style={{ borderLeft: '4px solid #d97706', background: '#fffbeb' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.5rem', marginBottom: '.5rem' }}>
            <h2 style={{ margin: 0, color: '#92400e' }}>Action Required: Unpaid Fees ({unpaidItems.length})</h2>
          </div>
          <div style={{ display: 'grid', gap: '.5rem' }}>
            {unpaidItems.map(item => (
              <div
                key={item.key}
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  flexWrap: 'wrap',
                  gap: '.5rem',
                  background: '#fff',
                  padding: '.6rem .8rem',
                  borderRadius: '6px',
                  border: '1px solid #fde68a',
                }}
              >
                <div>
                  <strong>{item.label}</strong> &middot; <span className="muted">{item.detail}</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '.6rem', flexWrap: 'wrap' }}>
                  <strong>{item.fee_amount}</strong>
                  {data?.stripe_enabled ? (
                    <BusyButton
                      type="button"
                      className="btn sm primary"
                      aria-label={payingKey === item.key ? `Redirecting to pay ${item.label}` : `Pay Online for ${item.label}`}
                      busy={payingKey === item.key}
                      onClick={() => handlePayOnline(item)}
                    >
                      {payingKey === item.key ? 'Redirecting…' : 'Pay Online'}
                    </BusyButton>
                  ) : data?.external_payment_url ? (
                    <a
                      className="btn sm primary"
                      aria-label={`Pay Online for ${item.label} (opens in new tab)`}
                      href={buildItemPaymentUrl(data.external_payment_url, {
                        reference_number: item.reference_number || (item.label.split(' ').slice(1).join(' ')),
                        fee_amount: item.fee_amount,
                        applicant_name: displayName || user.username,
                        applicant_email: user.email,
                        service_address: item.service_address || '',
                      })}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Pay Online
                    <span className="sr-only"> (opens in new tab)</span></a>
                  ) : (
                    <span className="muted" style={{ fontSize: '.82rem' }}>Pay at City Hall</span>
                  )}
                  {item.item_type === 'permit' && (
                    <button
                      type="button"
                      className="btn sm"
                      aria-label={`View ${item.label}`}
                      onClick={() => onNavigate(`my-permits/${item.item_id}`)}
                    >
                      View Permit <span aria-hidden="true">→</span>
                    </button>
                  )}
                  {item.item_type === 'reservation' && (
                    <button
                      type="button"
                      className="btn sm"
                      aria-label={`View ${item.label}`}
                      onClick={() => setTab('reservations')}
                    >
                      View Reservation <span aria-hidden="true">→</span>
                    </button>
                  )}
                  {item.item_type === 'bill' && (
                    <a
                      className="btn sm"
                      aria-label={`View / Pay ${item.label}`}
                      href={item.reference_number ? `/pay?ref=${encodeURIComponent(item.reference_number)}` : '/pay'}
                    >
                      View / Pay <span aria-hidden="true">→</span>
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(128px, 1fr))',
          gap: '.75rem',
          marginBottom: '1rem',
        }}
      >
        {enabled.has('permits') && (
          <button type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => onNavigate('my-permits')}>
            <div className="muted" style={{ fontSize: '.8rem' }}>Open Permits</div>
            <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{counts.open_permits ?? 0}</div>
            <div className="muted" style={{ fontSize: '.78rem' }}>{counts.total_permits ?? 0} total</div>
          </button>
        )}
        {enabled.has('permits') && (
          <button type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => onNavigate('my-permits')}>
            <div className="muted" style={{ fontSize: '.8rem' }}>Upcoming Inspections</div>
            <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{counts.upcoming_inspections ?? 0}</div>
            <div className="muted" style={{ fontSize: '.78rem' }}>{inspections.length} total</div>
          </button>
        )}
        {enabled.has('complaints') && (
          <button type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => onNavigate('my-complaints')}>
            <div className="muted" style={{ fontSize: '.8rem' }}>Open 311 Requests</div>
            <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{counts.open_complaints ?? 0}</div>
            <div className="muted" style={{ fontSize: '.78rem' }}>{counts.total_complaints ?? 0} total</div>
          </button>
        )}
        {showRentals && (
          <button type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => setTab('reservations')}>
            <div className="muted" style={{ fontSize: '.8rem' }}>Facility Bookings</div>
            <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{counts.reservations ?? 0}</div>
            <div className="muted" style={{ fontSize: '.78rem' }}>By account email</div>
          </button>
        )}
        {showFoia && (
          <button type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => setTab('records')}>
            <div className="muted" style={{ fontSize: '.8rem' }}>FOIA Requests</div>
            <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{counts.records_requests ?? 0}</div>
            <div className="muted" style={{ fontSize: '.78rem' }}>By account email</div>
          </button>
        )}
        <button type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => setTab('bills')}>
          <div className="muted" style={{ fontSize: '.8rem' }}>Bills &amp; Citations</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{counts.bills ?? 0}</div>
          <div className="muted" style={{ fontSize: '.78rem' }}>By account email</div>
        </button>
        <button type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => setTab('forms')}>
          <div className="muted" style={{ fontSize: '.8rem' }}>Forms &amp; Alerts</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>
            {(counts.form_submissions ?? 0) + (counts.subscriptions ?? 0)}
          </div>
          <div className="muted" style={{ fontSize: '.78rem' }}>
            {counts.form_submissions ?? 0} forms &middot; {counts.subscriptions ?? 0} alerts
          </div>
        </button>
      </div>

      <div className="card" style={{ padding: '.6rem .8rem' }}>
        <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between' }}>
          <div className="tabs" style={{ marginBottom: 0 }} role="tablist" aria-label="Account settings sections" onKeyDown={handleTabListKeyDown}>
            {[
              ['all', 'All Activity'],
              ...(showRentals ? [['reservations', `Reservations (${reservations.length})`]] : []),
              ...(showFoia ? [['records', `FOIA Requests (${recordsRequests.length})`]] : []),
              ['bills', `Bills & Citations (${bills.length})`],
              ['forms', `Forms & Alerts (${formSubmissions.length + subscriptions.length})`],
            ].map(([id, label]) => (
              <button role="tab" aria-selected={tab === id} {...tabAttrs('account', id, tab)} tabIndex={tab === id ? 0 : -1}
                key={id}
                type="button"
                className={`btn sm${tab === id ? ' active' : ''}`}
                onClick={() => setTab(id)}
              >
                {label}
              </button>
            ))}
          </div>
          <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap' }}>
            {showRentals && (
              <a className="btn sm" href="/reserve">Reserve Facility</a>
            )}
          </div>
        </div>
      </div>

      <div {...tabPanelAttrs('account', tab)} style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)' }}>
      {tab === 'contractor' && showContractor && (
        <ContractorProfileCard userEmail={user.email || ''} />
      )}

      {tab === 'all' && (enabled.has('permits') || enabled.has('complaints')) && (
        <div className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.75rem' }}>
          <div>
            <h2 style={{ margin: 0, fontSize: '1.05rem' }}>Permits, Licensing &amp; 311</h2>
            <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.88rem' }}>
              Manage permit applications{contractorsOn ? ', contractor credentials,' : ''} and 311 requests from their dedicated workspace views.
            </p>
          </div>
          <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
            {enabled.has('permits') && (
              <>
                <button type="button" className="btn sm" onClick={() => onNavigate('my-permits')}>
                  My Permits ({permits.length}) →
                </button>
                {contractorsOn && (
                  <button type="button" className="btn sm" onClick={() => onNavigate('my-account/contractor')}>
                    Contractor Registration →
                  </button>
                )}
              </>
            )}
            {enabled.has('complaints') && (
              <button type="button" className="btn sm" onClick={() => onNavigate('my-complaints')}>
                My Reports ({complaints.length}) →
              </button>
            )}
          </div>
        </div>
      )}

      {(tab === 'all' || tab === 'reservations') && showRentals && (
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.5rem' }}>
            <h2 style={{ marginTop: 0 }}>My Facility Reservations ({reservations.length})</h2>
            <a className="btn sm" href="/reserve">Browse Reservations &amp; Rentals →</a>
          </div>
          {reservations.length === 0 ? (
            <p className="muted">
              {user.email
                ? `No facility reservations found for ${user.email}.`
                : 'Add an email address above to see facility reservations matched to your email.'}
            </p>
          ) : (
            <div role="region" aria-label="My Facility Reservations" tabIndex={0} style={{ overflowX: 'auto' }}>
              <DataTable aria-label="My Facility Reservations">
                <thead>
                  <tr>
                    <th scope="col">Confirmation #</th>
                    <th scope="col">Facility</th>
                    <th scope="col">Event</th>
                    <th scope="col">Date &amp; Time</th>
                    <th scope="col">Status</th>
                    <th scope="col">Fee</th>
                  </tr>
                </thead>
                <tbody>
                  {reservations.map(r => (
                    <tr key={r.id}>
                      <td><strong>{r.reservation_number}</strong></td>
                      <td>{r.facility_name}</td>
                      <td>{r.event_title || '—'}</td>
                      <td>
                        {formatDateOnly(r.event_date)}
                        {r.rental_mode === 'hourly' && r.start_time ? ` (${formatTime12h(r.start_time)}–${formatTime12h(r.end_time)})` : ' (Full Day)'}
                      </td>
                      <td>
                        {statusBadge(r.status)}
                        {r.status === 'unconfirmed' && <div className="muted">Open the link we emailed you to finish this request.</div>}
                      </td>
                      <td>
                        {r.fee_amount || 'Free'}{' '}
                        {hasPayableFee(r.fee_amount) && statusBadge(r.payment_status)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </DataTable>
            </div>
          )}
        </div>
      )}

      {(tab === 'all' || tab === 'records') && showFoia && (
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.5rem' }}>
            <h2 style={{ marginTop: 0 }}>My FOIA / Public Records Requests ({recordsRequests.length})</h2>
            <a className="btn sm" href="/records">Submit New Request →</a>
          </div>
          {recordsRequests.length === 0 ? (
            <p className="muted">
              {user.email
                ? `No FOIA / public records requests found for ${user.email}.`
                : 'Add an email address above to see FOIA requests matched to your email.'}
            </p>
          ) : (
            <div role="region" aria-label="My FOIA / Public Records Requests" tabIndex={0} style={{ overflowX: 'auto' }}>
              <DataTable aria-label="My FOIA / Public Records Requests">
                <thead>
                  <tr>
                    <th scope="col">Request #</th>
                    <th scope="col">Subject</th>
                    <th scope="col">Department</th>
                    <th scope="col">Status</th>
                    <th scope="col">Due Date</th>
                    <th scope="col">Response File</th>
                  </tr>
                </thead>
                <tbody>
                  {recordsRequests.map(req => (
                    <tr key={req.id}>
                      <td><strong>{req.request_number}</strong></td>
                      <td>{req.subject}</td>
                      <td>{req.department}</td>
                      <td>{statusBadge(req.status)}</td>
                      <td>{formatDateOnly(req.due_date, '—')}</td>
                      <td>
                        {req.fulfillment_filename ? (
                          <a
                            className="btn sm"
                            href={`/api/records/requests/public-download/${encodeURIComponent(req.request_number)}`}
                            target="_blank"
                            rel="noreferrer"
                          >
                            Download ({req.fulfillment_filename})
                          <span className="sr-only"> (opens in new tab)</span></a>
                        ) : (
                          <span className="muted">—</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </DataTable>
            </div>
          )}
        </div>
      )}

      {(tab === 'all' || tab === 'bills') && (
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.5rem' }}>
            <h2 style={{ marginTop: 0 }}>My Utility Bills, Citations &amp; Fees ({bills.length})</h2>
            <a className="btn sm" href="/pay">Look Up by Account / Citation # →</a>
          </div>
          {bills.length === 0 ? (
            <p className="muted">
              {user.email
                ? `No utility bills or citations matched to ${user.email}.`
                : 'Add an email address above to link utility bills and citations, or look up by account/citation # on the public portal.'}
            </p>
          ) : (
            <div role="region" aria-label="My Utility Bills, Citations & Fees" tabIndex={0} style={{ overflowX: 'auto' }}>
              <DataTable aria-label="My Utility Bills, Citations & Fees">
                <thead>
                  <tr>
                    <th scope="col">Reference #</th>
                    <th scope="col">Type</th>
                    <th scope="col">Account / Address</th>
                    <th scope="col">Description</th>
                    <th scope="col">Amount</th>
                    <th scope="col">Due Date</th>
                    <th scope="col">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {bills.map(b => (
                    <tr key={b.id}>
                      <td><strong>{b.reference_number}</strong></td>
                      <td>{b.bill_type}</td>
                      <td>{b.account_number || b.service_address || '—'}</td>
                      <td>{b.description || '—'}</td>
                      <td>
                        <strong>{b.amount_due}</strong>
                        {b.payment_status === 'partial' && <div>Still due: ${centsToAmount(remainingCents(b))}</div>}
                      </td>
                      <td>{formatDateOnly(b.due_date, '—')}</td>
                      <td>{statusBadge(b.payment_status)}</td>
                    </tr>
                  ))}
                </tbody>
              </DataTable>
            </div>
          )}
        </div>
      )}

      {(tab === 'all' || tab === 'forms') && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Form Submissions &amp; Alert Subscriptions</h2>
          {enabled.has('communications') && (
            <div style={{ marginBottom: '1rem' }}>
              <h3>Submitted Forms ({formSubmissions.length})</h3>
              {formSubmissions.length === 0 ? (
                <p className="muted">
                  {user.email
                    ? `No form submissions found for ${user.email}.`
                    : 'Add an email address above to see form submissions matched to your email.'}
                </p>
              ) : (
                <div role="region" aria-label="Submitted Forms" tabIndex={0} style={{ overflowX: 'auto' }}>
                  <DataTable aria-label="Submitted Forms">
                    <thead>
                      <tr>
                        <th scope="col">Form</th>
                        <th scope="col">Type</th>
                        <th scope="col">Status</th>
                        <th scope="col">Submitted</th>
                      </tr>
                    </thead>
                    <tbody>
                      {formSubmissions.map(f => (
                        <tr key={f.id}>
                          <td><strong>{f.form_title}</strong></td>
                          <td>{f.form_kind}</td>
                          <td>{statusBadge(f.status)}</td>
                          <td>{formatDate(f.created_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </DataTable>
                </div>
              )}
            </div>
          )}

          <div>
            <h3>Email Alert Subscriptions ({subscriptions.length})</h3>
            {subscriptions.length === 0 ? (
              <p className="muted">
                No active email subscriptions{user.email ? ` for ${user.email}` : ''}.{' '}
                <a href="/notices">Subscribe to city alerts →</a>
              </p>
            ) : (
              <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
                {subscriptions.map(sub => (
                  <span key={sub.topic} className="badge published">
                    {TOPIC_LABELS[sub.topic] || sub.topic}
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
      </div>
    </div>
  );
}
