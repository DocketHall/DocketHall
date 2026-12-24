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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import DataTable from '../../core/DataTable.jsx';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import RefundDialog from './RefundDialog.jsx';
import SpotAnswerFields from './SpotAnswerFields.jsx';
import SpotDiagram, { formatCents } from './SpotDiagram.jsx';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import RowActions from '../../core/RowActions.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';

const BASE = '/api/calendar/spots';
const EMPTY_SALE = { name: '', email: '', phone: '', address: '', payment_method: 'check', payment_ref: '', application_received: false };

export default function SpotOrdersPanel({ maps, periods }) {
  const showToast = useToast();
  const [periodId, setPeriodId] = useState(() => String((periods.find((p) => p.on_sale) || periods[0])?.id || ''));
  const [mapId, setMapId] = useState('');
  const [loaded, setLoaded] = useState(null); // null until read, so a spot is never shown as open by mistake
  const [loadError, setLoadError] = useState('');
  const [picked, setPicked] = useState(() => new Set());
  const [sale, setSale] = useState(EMPTY_SALE);
  const [answers, setAnswers] = useState({});
  const [saleError, setSaleError] = useState(null);
  const [refunding, setRefunding] = useState(null); // the order and booking whose check or cash is given back
  const [received, setReceived] = useState({ payment_method: 'check', payment_ref: '' });
  const [busy, setBusy] = useState(false);
  const seq = useRef(0);

  const period = periods.find((p) => String(p.id) === periodId) || null;
  const periodMaps = maps.filter((m) => period?.map_ids.includes(m.id));
  const current = periodMaps.find((m) => String(m.id) === mapId) || periodMaps[0] || null;

  const load = useCallback(() => {
    if (!periodId) return Promise.resolve();
    const mine = ++seq.current;
    return fetchAllPages(`${BASE}/orders?period_id=${periodId}`, { firstPageBare: true })
      .then((d) => { if (mine === seq.current) { setLoaded(d); setLoadError(''); } })
      .catch((err) => { if (mine === seq.current) { setLoadError(err.message); } });
  }, [periodId]);

  useEffect(() => { setLoaded(null); setLoadError(''); setPicked(new Set()); load(); }, [load]);

  if (!period) return <div className="card"><p className="muted" style={{ margin: 0 }}>Add a map, then a season or show, to start taking reservations.</p></div>;

  const orders = loaded || [];
  const holders = new Map();
  for (const o of orders) {
    for (const b of o.bookings) {
      if (b.status === 'confirmed' || b.status === 'held') holders.set(b.spot_id, { order: o, booking: b });
    }
  }
  const chosen = [...picked].filter((id) => !holders.has(id)); // someone else may have taken one since
  const spotLabels = new Map(maps.flatMap((m) => m.groups.flatMap((g) => g.spots.map((s) => [s.id, `${m.name} ${s.label}`]))));
  const rows = orders.flatMap((o) => o.bookings.map((b) => ({ o, b })));

  /** Resolves to whether it worked. A refusal is a toast, unless `onError` shows it in a form. */
  async function run(action, done, onError = (err) => showToast(err.message, 'error')) {
    setBusy(true);
    try {
      await action();
      showToast(done);
      await load();
      return true;
    } catch (err) {
      onError(err);
      await load();
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function sell(e) {
    e.preventDefault();
    setSaleError(null);
    const ok = await run(() => api(`${BASE}/orders`, {
      method: 'POST',
      body: { ...sale, period_id: period.id, spot_ids: chosen, answers: Object.fromEntries(chosen.filter((id) => answers[id]).map((id) => [id, answers[id]])) },
    }), 'Reservation recorded', setSaleError);
    if (ok) {
      setSale(EMPTY_SALE);
      setPicked(new Set());
      setAnswers({});
    }
  }

  const cancelUrl = (b) => `${BASE}/bookings/${b.id}/cancel`;

  async function cancel(o, b, refund) {
    if (refund && o.payment_method !== 'stripe') {
      setRefunding({ order: o, booking: b });
      return;
    }
    const message = refund
      ? `Cancel ${b.map_name} ${b.spot_label} for ${o.buyer_name} and refund ${formatCents(b.price_cents)} to the card?`
      : `Cancel ${b.map_name} ${b.spot_label} for ${o.buyer_name} without a refund?`;
    if (await confirmAction(message)) {
      await run(() => api(cancelUrl(b), { method: 'POST', body: { refund, refund_ref: '' } }), 'Cancelled');
    }
  }

  async function giveBack(reference) {
    await api(cancelUrl(refunding.booking), { method: 'POST', body: { refund: true, refund_ref: reference } });
    showToast('Cancelled');
    await load();
  }

  const typed = (key) => ({ value: sale[key], onChange: (e) => setSale({ ...sale, [key]: e.target.value }) });

  const awaiting = orders.filter((o) => o.status === 'awaiting_payment');

  async function releaseAll() {
    const count = awaiting.length === 1 ? 'the 1 reservation' : `all ${awaiting.length} reservations`;
    if (await confirmAction(`Release ${count} awaiting payment for ${period.name}? Every spot goes back on sale, and the buyers are not emailed. This cannot be undone.`)) {
      await run(() => api(`${BASE}/periods/${period.id}/release-unpaid`, { method: 'POST' }), 'Released');
    }
  }

  return (
    <>
      <div className="card">
        <div className="row">
          <div className="field">
            <label htmlFor="spot-orders-period">Season or show</label>
            <select id="spot-orders-period" value={periodId} onChange={(e) => setPeriodId(e.target.value)}>
              {periods.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          {current && (
            <div className="field">
              <label htmlFor="spot-orders-map">Map</label>
              <select id="spot-orders-map" value={current.id} onChange={(e) => setMapId(e.target.value)}>
                {periodMaps.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
              </select>
            </div>
          )}
        </div>
        {loadError && (
          <div role="alert" className="error-msg">
            Reservations could not be loaded: {loadError}{' '}
            <button type="button" className="btn sm" onClick={load}>Try Again</button>
          </div>
        )}
        {!loaded && !loadError && <p role="status" className="muted">Loading…</p>}
        {current && loaded && (
          <>
            <p className="muted">Select open spots to record a paper application. The form appears below the diagram.</p>
            <SpotDiagram
              groups={current.groups}
              look={current}
              selected={new Set(chosen)}
              describe={(s) => {
                const held = holders.get(s.id);
                if (held) return { text: held.order.buyer_name, kind: 'taken', disabled: true };
                if (s.is_blocked) return { text: 'blocked', kind: 'unavailable', disabled: true };
                return { text: 'open', kind: 'open' };
              }}
              onPick={(s) => setPicked((prev) => {
                const next = new Set(prev);
                if (!next.delete(s.id)) next.add(s.id);
                return next;
              })}
            />
          </>
        )}
      </div>

      {chosen.length > 0 && (
        <div className="card">
          <h2>Record a paper application</h2>
          <form className="form-stack" onSubmit={sell}>
            <Field label="Applicant name" required>
              <input name="name" maxLength={200} {...typed('name')} />
            </Field>
            <div className="field-row">
              <Field label="Email">
                <input name="email" type="email" autoComplete="off" maxLength={320} {...typed('email')} />
              </Field>
              <Field label="Phone">
                <input name="phone" type="tel" autoComplete="off" maxLength={128} {...typed('phone')} />
              </Field>
            </div>
            <Field label="Address">
              <input name="address" maxLength={256} {...typed('address')} />
            </Field>
            <div className="field-row">
              <Field label="Paid by">
                <select name="payment_method" {...typed('payment_method')}>
                  <option value="check">Check</option>
                  <option value="cash">Cash</option>
                </select>
              </Field>
              <Field label={sale.payment_method === 'check' ? 'Check number' : 'Receipt number'} required={sale.payment_method === 'check'}>
                <input name="payment_ref" maxLength={128} {...typed('payment_ref')} />
              </Field>
            </div>
            {period.fields.length > 0 && chosen.map((id, i) => (
              <fieldset key={id} className="form-section">
                <legend>{spotLabels.get(id)}</legend>
                <SpotAnswerFields
                  id={id}
                  fields={period.fields}
                  values={answers[id]}
                  onChange={(values) => setAnswers((a) => ({ ...a, [id]: values }))}
                  above={i > 0 ? { label: spotLabels.get(chosen[i - 1]), values: answers[chosen[i - 1]] } : null}
                />
              </fieldset>
            ))}
            <label className="check">
              <input type="checkbox" name="application_received" required checked={sale.application_received} onChange={(e) => setSale({ ...sale, application_received: e.target.checked })} />
              <span>The signed application and the payment are both in hand (required)</span>
            </label>
            <FormError error={saleError} />
            <div className="form-actions"><BusyButton type="submit" className="btn primary" busy={busy}>Record {chosen.length} {chosen.length === 1 ? 'spot' : 'spots'}</BusyButton></div>
          </form>
        </div>
      )}

      {awaiting.length > 0 && (
        <div className="card">
          <h2>Awaiting payment ({awaiting.length})</h2>
          <p>
            <BusyButton className="btn sm danger" busy={busy} onClick={releaseAll}>Release all unpaid</BusyButton>
          </p>
          <div className="row">
            <div className="field">
              <label htmlFor="spot-received-method">Paid by</label>
              <select id="spot-received-method" value={received.payment_method} onChange={(e) => setReceived({ ...received, payment_method: e.target.value })}>
                <option value="check">Check</option>
                <option value="cash">Cash</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="spot-received-ref">{received.payment_method === 'check' ? 'Check number received' : 'Receipt number'}</label>
              <input id="spot-received-ref" maxLength={128} value={received.payment_ref} onChange={(e) => setReceived({ ...received, payment_ref: e.target.value })} />
            </div>
          </div>
          <ul>
            {awaiting.map((o) => (
              <li key={o.id} style={{ marginBottom: '.5rem' }}>
                <strong>{o.buyer_name}</strong>: {o.bookings.map((b) => `${b.map_name} ${b.spot_label}`).join(', ')} · {formatCents(o.total_cents)} due {o.pay_by}{' '}
                <BusyButton className="btn sm primary" busy={busy} aria-label={`Record payment from ${o.buyer_name}`} onClick={async () => {
                  if (await run(() => api(`${BASE}/orders/${o.id}/payment`, { method: 'POST', body: received }), 'Payment recorded')) setReceived({ ...received, payment_ref: '' });
                }}>Record payment</BusyButton>{' '}
                <BusyButton className="btn sm" busy={busy} aria-label={`Release the spots held for ${o.buyer_name}`} onClick={async () => {
                  if (await confirmAction(`Put ${o.buyer_name}'s spots back on sale?`)) await run(() => api(`${BASE}/orders/${o.id}/release`, { method: 'POST' }), 'Released');
                }}>Release</BusyButton>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="card">
        <h2>Reservations</h2>
        {!rows.length ? <p className="muted">{loaded ? 'No reservations yet.' : 'Reservations are not loaded.'}</p> : (
          <div role="region" aria-label="Spot reservations" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Spot reservations">
              <thead><tr><th scope="col">Spot</th><th scope="col">Holder</th><th scope="col">Details</th><th scope="col">Payment</th><th scope="col">Sticker / ticket #</th><th scope="col">Actions</th></tr></thead>
              <tbody>
                {rows.map(({ o, b }) => (
                  <tr key={b.id}>
                    <td><strong>{b.map_name} {b.spot_label}</strong><div className="muted">{b.status}</div></td>
                    <td>{o.buyer_name}<div className="muted">{o.buyer_email} {o.buyer_phone}</div><div className="muted">{o.buyer_address}</div></td>
                    <td>
                      {Object.entries(b.answers).filter(([, v]) => v).map(([k, v]) => <div key={k} className="muted">{period.fields.find((f) => f.key === k)?.label || k}: {v}</div>)}
                      {o.has_attachment && <a href={`${BASE}/orders/${o.id}/attachment`}>Download {o.attachment_name}</a>}
                    </td>
                    <td>{o.payment_status.replace('_', ' ')}<div className="muted">{o.payment_method} {o.payment_method === 'stripe' ? '' : o.payment_ref}</div></td>
                    <td>
                      <input aria-label={`Sticker or ticket number for ${b.map_name} ${b.spot_label}`} defaultValue={b.tag_number} maxLength={128} style={{ width: '7rem' }} onBlur={(e) => { if (e.target.value.trim() !== b.tag_number) run(() => api(`${BASE}/bookings/${b.id}`, { method: 'PATCH', body: { tag_number: e.target.value } }), 'Number saved'); }} />
                    </td>
                    <td>
                      {b.status === 'confirmed' && (
                        <RowActions label={`More actions for ${b.map_name} ${b.spot_label}`}>
                          <BusyButton className="btn sm danger" busy={busy} aria-label={`Cancel & refund ${b.map_name} ${b.spot_label}`} onClick={() => cancel(o, b, true)}>Cancel &amp; refund</BusyButton>
                          <BusyButton className="btn sm" busy={busy} aria-label={`Cancel only ${b.map_name} ${b.spot_label}, without a refund`} onClick={() => cancel(o, b, false)}>Cancel only</BusyButton>
                        </RowActions>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        )}
      </div>
      {refunding && <RefundDialog order={refunding.order} booking={refunding.booking} onRefund={giveBack} onClose={() => setRefunding(null)} />}
    </>
  );
}
