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

import React, { useCallback, useEffect, useState } from 'react';
import SpotDiagram, { formatCents } from './SpotDiagram.jsx';
import { periodToShow } from './periodToShow.js';
import { ApiError, formatApiError } from '../../core/api.js';
import { loadKnownContact, saveKnownContact } from '../../core/contactPrefill.js';
import { confirmPayment } from '../../core/billPayments.js';
import { publicJson, startCheckout } from '../../public/publicJson.js';
import { publicRequest } from '../../core/publicRequest.js';

const STORAGE_KEY = 'dockethall_spot_order';
const BASE = '/api/calendar/spots/public';

const readStored = () => {
  try { return sessionStorage.getItem(STORAGE_KEY) || ''; } catch { return ''; }
};
const store = (value) => {
  try {
    if (value) sessionStorage.setItem(STORAGE_KEY, value);
    else sessionStorage.removeItem(STORAGE_KEY);
  } catch { /* private browsing: the hold simply cannot be resumed */ }
};

/** "March 1, 2027, 8:00 AM" from a city-local "YYYY-MM-DDTHH:MM", without shifting time zones. */
function wallTime(value) {
  const [d, t] = String(value).split('T');
  const [y, m, day] = d.split('-').map(Number);
  const [h, min] = (t || '00:00').split(':').map(Number);
  return new Date(y, m - 1, day, h, min).toLocaleString(undefined, { dateStyle: 'long', timeStyle: 'short' });
}

/** Dates alone when a period covers whole days. */
function span(period) {
  const wholeDays = period.starts_at.endsWith('T00:00') && period.ends_at.endsWith('T23:59');
  if (!wholeDays) return `${wallTime(period.starts_at)} to ${wallTime(period.ends_at)}`;
  return `${wallDay(period.starts_at)} to ${wallDay(period.ends_at)}`;
}

/** "March 8, 2027" from "YYYY-MM-DD". */
function wallDay(value) {
  const [y, m, d] = String(value).slice(0, 10).split('-').map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { dateStyle: 'long' });
}

const returningFromPayment = () => new URLSearchParams(window.location.search).get('payment') === 'success';

export default function SpotsPublicSection({ me = null, stripeEnabled = false, paymentChecks = 0, linkName = '' }) {
  // Back from checkout: show no payment form until the payment has been looked up.
  const [confirming] = useState(returningFromPayment);
  const [periods, setPeriods] = useState([]);
  const [periodId, setPeriodId] = useState('');
  const [mapId, setMapId] = useState('');
  const [layout, setLayout] = useState(null);
  const [picked, setPicked] = useState(() => new Map());
  const [asList, setAsList] = useState(false);
  const [buyer, setBuyer] = useState(() => {
    const known = loadKnownContact(me);
    return { name: known.name, email: known.email, phone: known.phone };
  });
  const [order, setOrder] = useState(null);
  const [answers, setAnswers] = useState({});
  const [address, setAddress] = useState('');
  const [accepted, setAccepted] = useState(false);
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [payLater, setPayLater] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  // Asked to pay later, and must first open the emailed link.
  const waitingForLink = Boolean(order?.needs_email_confirmation);
  const [changing, setChanging] = useState(false);

  const period = periods.find((p) => String(p.id) === String(periodId)) || null;

  useEffect(() => {
    publicJson(BASE)
      .then((d) => {
        const list = (d?.periods || []).filter((p) => !linkName || p.link_name === linkName);
        setPeriods(list);
        const first = periodToShow(list);
        if (first) {
          setPeriodId(String(first.id));
          setMapId(String(first.maps[0].id));
        }
      })
      .catch((err) => setError(err.message));
    const number = readStored();
    if (number) {
      publicJson(`${BASE}/orders/${encodeURIComponent(number)}`)
        .then((o) => {
          if (o.status === 'held' || o.status === 'awaiting_payment') setOrder(o);
          else {
            store('');
            if (o.status === 'confirmed') setNotice(`Your reservation ${o.order_number} is confirmed.`);
          }
        })
        .catch(() => store(''));
    }
  }, [paymentChecks, linkName]);

  const loadLayout = useCallback(() => {
    if (!periodId || !mapId) return;
    publicJson(`${BASE}/periods/${periodId}/maps/${mapId}`)
      .then(setLayout)
      .catch((err) => setError(err.message));
  }, [periodId, mapId]);

  useEffect(() => { setLayout(null); loadLayout(); }, [loadLayout]);

  const checkConfirmed = useCallback(async (number) => {
    try {
      const o = await publicJson(`${BASE}/orders/${encodeURIComponent(number)}`);
      setError('');
      if (o.status === 'held' || o.status === 'awaiting_payment') setOrder(o);
      else {
        store('');
        setOrder(null);
        if (o.status === 'confirmed') setNotice(`Your reservation ${o.order_number} is confirmed.`);
        else setError('The link was not opened in time, so your spots went back on sale. Please choose them again.');
        loadLayout();
      }
    } catch (err) {
      setError(err.message);
    }
  }, [loadLayout]);

  // The link opens in another tab or app: look again when the buyer comes back to this page.
  const waitingNumber = waitingForLink ? order.order_number : '';
  useEffect(() => {
    if (!waitingNumber) return undefined;
    const look = () => checkConfirmed(waitingNumber);
    window.addEventListener('focus', look);
    return () => window.removeEventListener('focus', look);
  }, [waitingNumber, checkConfirmed]);

  if (!periods.length && !order && !notice) return null;
  const awaitingPayment = confirming && paymentChecks === 0;

  const spots = (layout?.groups || []).flatMap((g) => g.spots);
  const canBuy = Boolean(period?.on_sale && (stripeEnabled || period.pay_later_days > 0));
  const total = [...picked.values()].reduce((sum, s) => sum + s.price_cents, 0);

  function toggle(spot) {
    setPicked((prev) => {
      const next = new Map(prev);
      if (next.has(spot.id)) next.delete(spot.id);
      else next.set(spot.id, { ...spot, mapName: layout.name });
      return next;
    });
  }

  async function hold(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const o = await publicJson(`${BASE}/orders`, {
        method: 'POST',
        body: JSON.stringify({ ...buyer, period_id: Number(periodId), spot_ids: [...picked.keys()] }),
      });
      saveKnownContact(buyer);
      store(o.order_number);
      setOrder(o);
      setPicked(new Map());
    } catch (err) {
      setError(err.message);
      loadLayout();
    } finally {
      setBusy(false);
    }
  }

  async function release() {
    setBusy(true);
    setError('');
    try {
      await publicJson(`${BASE}/orders/${encodeURIComponent(order.order_number)}`, {
        method: 'DELETE', headers: { 'X-Requested-With': 'fetch' },
      });
    } catch {
      /* an expired hold is already released */
    }
    store('');
    setOrder(null);
    setAnswers({});
    setBusy(false);
    loadLayout();
  }

  function reserveAnother() {
    store('');
    setOrder(null);
    setAnswers({});
    loadLayout();
  }

  async function submit(e) {
    e.preventDefault();
    // With no card payments, the only button is the pay-later one.
    const later = payLater || !stripeEnabled;
    setBusy(true);
    setError('');
    try {
      const form = new FormData();
      form.append('payload', JSON.stringify({ address, waiver_accepted: accepted, answers }));
      if (file) form.append('file', file);
      const res = await publicRequest(`${BASE}/orders/${encodeURIComponent(order.order_number)}/details`, {
        method: 'POST', body: form,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new ApiError(formatApiError(data, 'Your application could not be saved'), res.status, data?.detail);
      if (later) {
        setOrder(await publicJson(`${BASE}/orders/${encodeURIComponent(order.order_number)}/pay-later`, {
          method: 'POST', headers: { 'X-Requested-With': 'fetch' },
        }));
        setChanging(false);
        setBusy(false);
      } else if (!(await confirmPayment(`spot order ${order.order_number}`, formatCents(order.total_cents)))) {
        setBusy(false);
      } else {
        await startCheckout('spot_order', order.id, order.order_number);
      }
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  const setAnswer = (bookingId, key, value) => setAnswers((prev) => ({ ...prev, [bookingId]: { ...prev[bookingId], [key]: value } }));
  const form = order?.period;

  return (
    <div className="card" id="spot-reservations">
      <h2>Reserve a Spot</h2>
      {notice && <p role="status">{notice}</p>}
      {error && <div role="alert" className="error-msg">{error}</div>}

      {order && awaitingPayment ? (
        <p role="status">Confirming your payment…</p>
      ) : order?.status === 'awaiting_payment' ? (
        <div role="status">
          <p>
            <strong>Reserved. Pay {formatCents(order.total_cents)} by {wallDay(order.pay_by)}</strong> or the spot goes back on sale.
          </p>
          <ul>{order.bookings.map((b) => <li key={b.id}>{b.map_name}, spot {b.spot_label}</li>)}</ul>
          {form.pay_later_instructions && <p style={{ whiteSpace: 'pre-wrap' }}>{form.pay_later_instructions}</p>}
          <p>Reference number: <strong>{order.order_number}</strong></p>
          <div className="row">
            <button type="button" className="btn primary" onClick={reserveAnother}>Reserve another spot</button>
            <button type="button" className="btn" disabled={busy} onClick={release}>Cancel this reservation</button>
          </div>
        </div>
      ) : waitingForLink && !changing ? (
        <div role="status">
          <p>
            <strong>Check your email to keep your spots.</strong> We sent a link to the address you gave. Open it and
            select Keep My Spots before {new Date(order.hold_expires_at).toLocaleTimeString(undefined, { timeStyle: 'short' })}, or the spots go back on sale.
          </p>
          <ul>{order.bookings.map((b) => <li key={b.id}>{b.map_name}, spot {b.spot_label}</li>)}</ul>
          <p>Reference number: <strong>{order.order_number}</strong></p>
          <div className="row">
            <button type="button" className="btn primary" onClick={() => checkConfirmed(order.order_number)}>I opened the link</button>
            <button type="button" className="btn" onClick={() => setChanging(true)}>Go back to payment</button>
            <button type="button" className="btn" disabled={busy} onClick={release}>Release these spots</button>
          </div>
        </div>
      ) : order ? (
        <form onSubmit={submit} aria-label="Finish your reservation">
          <p>
            Held for you until <strong>{new Date(order.hold_expires_at).toLocaleTimeString(undefined, { timeStyle: 'short' })}</strong>.
            Reference number: <strong>{order.order_number}</strong>
          </p>
          {order.bookings.map((b) => (
            <fieldset key={b.id}>
              <legend>{b.map_name}, spot {b.spot_label} ({formatCents(b.price_cents)})</legend>
              <div className="row">
                {form.fields.map((f) => (
                  <div className="field" key={f.key}>
                    <label htmlFor={`spot-${b.id}-${f.key}`}>{f.label}{f.required ? ' *' : ''}</label>
                    {f.type === 'select' ? (
                      <select id={`spot-${b.id}-${f.key}`} required={f.required} value={answers[b.id]?.[f.key] || ''} onChange={(e) => setAnswer(b.id, f.key, e.target.value)}>
                        <option value="">Choose…</option>
                        {f.options.map((o) => <option key={o} value={o}>{o}</option>)}
                      </select>
                    ) : (
                      <input id={`spot-${b.id}-${f.key}`} maxLength={128} required={f.required} value={answers[b.id]?.[f.key] || ''} onChange={(e) => setAnswer(b.id, f.key, e.target.value)} />
                    )}
                  </div>
                ))}
              </div>
            </fieldset>
          ))}
          {form.address_required && (
            <div className="field">
              <label htmlFor="spot-address">Your address *</label>
              <input id="spot-address" required maxLength={300} autoComplete="street-address" value={address} onChange={(e) => setAddress(e.target.value)} />
            </div>
          )}
          {form.attachment_required && (
            <div className="field">
              <label htmlFor="spot-file">{form.attachment_label || 'Required document'} * (PDF or photo, 8 MB or smaller)</label>
              <input id="spot-file" type="file" accept=".pdf,.jpg,.jpeg,.png,.webp,.heic" required={!order.details_complete} onChange={(e) => setFile(e.target.files?.[0] || null)} />
            </div>
          )}
          {form.waiver_text.trim() && (
            <>
              <div className="spot-waiver" role="region" aria-label="Agreement" tabIndex={0}>{form.waiver_text}</div>
              <label>
                <input type="checkbox" required checked={accepted} onChange={(e) => setAccepted(e.target.checked)} /> I accept this agreement *
              </label>
            </>
          )}
          {form.pay_later_days > 0 && (
            <p className="muted">
              Paying later: bring or drop off payment within {form.pay_later_days} days to keep your spot. We may email you a link to open first.
            </p>
          )}
          <div className="row" style={{ marginTop: '.75rem' }}>
            {stripeEnabled && (
              <button type="submit" className="btn primary" disabled={busy} onClick={() => setPayLater(false)}>Pay {formatCents(order.total_cents)} now</button>
            )}
            {form.pay_later_days > 0 && (
              <button type="submit" className={`btn${stripeEnabled ? '' : ' primary'}`} disabled={busy} onClick={() => setPayLater(true)}>
                I will pay {formatCents(order.total_cents)} by check or in person
              </button>
            )}
            <button type="button" className="btn" disabled={busy} onClick={release}>Release these spots</button>
          </div>
        </form>
      ) : period && (
        <>
          <div className="row">
            <div className="field">
              <label htmlFor="spot-period">What to reserve</label>
              <select id="spot-period" value={periodId} onChange={(e) => {
                const next = periods.find((p) => String(p.id) === e.target.value);
                setPeriodId(e.target.value);
                setMapId(String(next.maps[0].id));
                setPicked(new Map());
              }}>
                {periods.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="spot-map">Location</label>
              <select id="spot-map" value={mapId} onChange={(e) => setMapId(e.target.value)}>
                {period.maps.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
              </select>
            </div>
          </div>
          <p className="muted">
            {span(period)} · {formatCents(period.price_cents)} per spot
          </p>
          {!period.on_sale && (
            <p role="status">
              <strong>{period.sales_closed
                ? `Sales closed ${wallTime(period.sales_close_at || period.ends_at)}.`
                : `Sales open ${wallTime(period.sales_open_at)}.`}</strong>
            </p>
          )}
          {period.on_sale && !stripeEnabled && !period.pay_later_days && <p role="status">Online payment is not available. Please contact city hall to reserve.</p>}
          {!layout ? <p className="muted" role="status">Loading diagram…</p> : (
            <>
              {layout.description && <p>{layout.description}</p>}
              <button type="button" className="btn sm" aria-pressed={asList} onClick={() => setAsList(!asList)}>
                Show as a list
              </button>
              {asList ? (
                <fieldset>
                  <legend>Open spots at {layout.name}</legend>
                  {!spots.some((s) => s.state === 'open') && <p className="muted">Nothing is open here.</p>}
                  {spots.filter((s) => s.state === 'open').map((s) => (
                    <label key={s.id} className="spot-list-item">
                      <input type="checkbox" disabled={!canBuy} checked={picked.has(s.id)} onChange={() => toggle(s)} /> Spot {s.label}
                    </label>
                  ))}
                </fieldset>
              ) : (
                <SpotDiagram
                  groups={layout.groups}
                  look={layout}
                  selected={new Set(picked.keys())}
                  describe={(s) => ({ text: s.state, kind: s.state, disabled: s.state !== 'open' })}
                  onPick={canBuy ? toggle : undefined}
                />
              )}
            </>
          )}
          {picked.size > 0 && (
            <form onSubmit={hold} aria-label="Hold your spots">
              <p role="status">
                Selected: {[...picked.values()].map((s) => `${s.mapName} ${s.label}`).join(', ')} · {formatCents(total)}
              </p>
              <div className="row">
                <div className="field">
                  <label htmlFor="spot-name">Your name *</label>
                  <input id="spot-name" required maxLength={200} autoComplete="name" value={buyer.name} onChange={(e) => setBuyer({ ...buyer, name: e.target.value })} />
                </div>
                <div className="field">
                  <label htmlFor="spot-email">Email *</label>
                  <input id="spot-email" type="email" required maxLength={320} autoComplete="email" value={buyer.email} onChange={(e) => setBuyer({ ...buyer, email: e.target.value })} />
                </div>
                <div className="field">
                  <label htmlFor="spot-phone">Phone</label>
                  <input id="spot-phone" type="tel" maxLength={128} autoComplete="tel" value={buyer.phone} onChange={(e) => setBuyer({ ...buyer, phone: e.target.value })} />
                </div>
                <button type="submit" className="btn primary" disabled={busy}>Hold for {period.hold_minutes} minutes</button>
              </div>
            </form>
          )}
        </>
      )}
    </div>
  );
}
