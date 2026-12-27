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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import RefundDialog from './RefundDialog.jsx';
import { formatCents } from '../../core/money.js';
import SpotDiagram from './SpotDiagram.jsx';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import SpotPaperSaleForm from './SpotPaperSaleForm.jsx';
import SpotAwaitingPayment from './SpotAwaitingPayment.jsx';
import SpotReservationsTable from './SpotReservationsTable.jsx';
import type { FormEvent } from 'react';
import type { PaperSale, SpotAnswers, StaffSpotBooking, StaffSpotMap, StaffSpotOrder, StaffSpotPeriod } from './types.js';

const BASE = '/api/calendar/spots';
const EMPTY_SALE: PaperSale = { name: '', email: '', phone: '', address: '', payment_method: 'check', payment_ref: '', application_received: false };

/** Who holds each spot: confirmed and held bookings only. */
function bookingHolders(orders: StaffSpotOrder[]) {
  const holders = new Map<number, { order: StaffSpotOrder; booking: StaffSpotBooking }>();
  for (const o of orders) {
    for (const b of o.bookings) {
      if (b.status === 'confirmed' || b.status === 'held') holders.set(b.spot_id, { order: o, booking: b });
    }
  }
  return holders;
}

export default function SpotOrdersPanel({ maps, periods }: { maps: StaffSpotMap[]; periods: StaffSpotPeriod[] }) {
  const showToast = useToast();
  const [periodId, setPeriodId] = useState(() => String((periods.find((p) => p.on_sale) || periods[0])?.id || ''));
  const [mapId, setMapId] = useState('');
  const [loaded, setLoaded] = useState<StaffSpotOrder[] | null>(null); // null until read, so a spot is never shown as open by mistake
  const [loadError, setLoadError] = useState('');
  const [picked, setPicked] = useState(() => new Set<number>());
  const [sale, setSale] = useState(EMPTY_SALE);
  const [answers, setAnswers] = useState<Record<number, SpotAnswers>>({});
  const [saleError, setSaleError] = useState<unknown>(null);
  const [refunding, setRefunding] = useState<{ order: StaffSpotOrder; booking: StaffSpotBooking } | null>(null); // the order and booking whose check or cash is given back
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

  if (!period) return <div className="card"><p className="muted flush">Add a map, then a season or show, to start taking reservations.</p></div>;

  const orders = loaded || [];
  const holders = bookingHolders(orders);
  const chosen = [...picked].filter((id) => !holders.has(id)); // someone else may have taken one since
  const spotLabels = new Map(maps.flatMap((m) => m.groups.flatMap((g) => g.spots.map((s) => [s.id, `${m.name} ${s.label}`]))));
  const rows = orders.flatMap((o) => o.bookings.map((b) => ({ o, b })));

  /** Resolves to whether it worked. A refusal is a toast, unless `onError` shows it in a form. */
  async function run(action: () => Promise<unknown>, done: string, onError: (err: unknown) => void = (err) => showToast((err as Error).message, 'error')) {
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

  async function sell(e: FormEvent) {
    e.preventDefault();
    setSaleError(null);
    const ok = await run(() => api(`${BASE}/orders`, {
      method: 'POST',
      body: { ...sale, period_id: period!.id, spot_ids: chosen, answers: Object.fromEntries(chosen.filter((id) => answers[id]).map((id) => [id, answers[id]])) },
    }), 'Reservation recorded', setSaleError);
    if (ok) {
      setSale(EMPTY_SALE);
      setPicked(new Set());
      setAnswers({});
    }
  }

  const cancelUrl = (b: StaffSpotBooking) => `${BASE}/bookings/${b.id}/cancel`;

  async function cancel(o: StaffSpotOrder, b: StaffSpotBooking, refund: boolean) {
    if (refund && o.payment_method !== 'stripe') {
      setRefunding({ order: o, booking: b });
      return;
    }
    const told = o.buyer_email
      ? `${o.buyer_email} is emailed about it, if outgoing email is set up.`
      : 'No email address was given, so tell them yourself.';
    const message = refund
      ? `Cancel ${b.map_name} ${b.spot_label} for ${o.buyer_name} and refund ${formatCents(b.price_cents)} to the card? ${told}`
      : `Cancel ${b.map_name} ${b.spot_label} for ${o.buyer_name} without a refund? ${told}`;
    if (await confirmAction(message)) {
      await run(() => api(cancelUrl(b), { method: 'POST', body: { refund, refund_ref: '' } }), 'Cancelled');
    }
  }

  async function giveBack(reference: string) {
    await api(cancelUrl(refunding!.booking), { method: 'POST', body: { refund: true, refund_ref: reference } });
    showToast('Cancelled');
    await load();
  }


  const awaiting = orders.filter((o) => o.status === 'awaiting_payment');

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
        <SpotPaperSaleForm
          period={period} chosen={chosen} spotLabels={spotLabels} sale={sale} setSale={setSale} answers={answers} setAnswers={setAnswers}
          saleError={saleError} busy={busy} onSubmit={sell}
        />
      )}

      {awaiting.length > 0 && (
        <SpotAwaitingPayment awaiting={awaiting} period={period} received={received} setReceived={setReceived} busy={busy} run={run} />
      )}

      <SpotReservationsTable rows={rows} loaded={loaded} period={period} busy={busy} run={run} cancel={cancel} />
      {refunding && <RefundDialog order={refunding.order} booking={refunding.booking} onRefund={giveBack} onClose={() => setRefunding(null)} />}
    </>
  );
}
