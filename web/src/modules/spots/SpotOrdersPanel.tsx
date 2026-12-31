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
import LoadError from '../../core/LoadError.jsx';
import RefundDialog from './RefundDialog.jsx';
import SpotDiagram from './SpotDiagram.jsx';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import { listOf, refresh, useLoaded } from '../../core/loaded.js';
import SpotPaperSaleForm from './SpotPaperSaleForm.jsx';
import SpotAwaitingPayment from './SpotAwaitingPayment.jsx';
import SpotReservationsTable from './SpotReservationsTable.jsx';
import type { FormEvent } from 'react';
import type { PaperSale, SpotAnswers, StaffSpotBooking, StaffSpotMap, StaffSpotOrder, StaffSpotPeriod } from './types.js';
import type { SpotOrderOut } from '../../core/apiTypes/index.js';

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

const loadOrders = (address: string) => fetchAllPages<SpotOrderOut>(address, { firstPageBare: true });

export default function SpotOrdersPanel({ maps, periods }: { maps: StaffSpotMap[]; periods: StaffSpotPeriod[] }) {
  const showToast = useToast();
  const [periodId, setPeriodId] = useState(() => String((periods.find((p) => p.on_sale) || periods[0])?.id || ''));
  const [mapId, setMapId] = useState('');
  const { data, error: loadError, reload } = useLoaded<StaffSpotOrder[]>('rows', periodId ? `${BASE}/orders?period_id=${periodId}` : null, loadOrders);
  const loaded = data ?? null; // null until read, so a spot is never shown as open by mistake
  const [picked, setPicked] = useState(() => new Set<number>());
  const [sale, setSale] = useState(EMPTY_SALE);
  const [answers, setAnswers] = useState<Record<number, SpotAnswers>>({});
  const [saleError, setSaleError] = useState<unknown>(null);
  const [refunding, setRefunding] = useState<{ order: StaffSpotOrder; booking: StaffSpotBooking } | null>(null); // the order and booking whose check or cash is given back
  const [received, setReceived] = useState({ payment_method: 'check', payment_ref: '' });
  const [busy, setBusy] = useState(false);

  const period = periods.find((p) => String(p.id) === periodId) || null;
  const periodMaps = maps.filter((m) => period?.map_ids.includes(m.id));
  const current = periodMaps.find((m) => String(m.id) === mapId) || periodMaps[0] || null;

  if (!period) return <div className="card"><p className="muted flush">Add a map, then a season or show, to start taking reservations.</p></div>;

  const orders = listOf(data);
  const holders = bookingHolders(orders);
  const chosen = [...picked].filter((id) => !holders.has(id)); // someone else may have taken one since
  const spotLabels = new Map(maps.flatMap((m) => m.groups.flatMap((g) => g.spots.map((s) => [s.id, `${m.name} ${s.label}`]))));
  const rows = orders.flatMap((o) => o.bookings.map((b) => ({ o, b })));

  /** Resolves to whether it worked. A refusal is a toast, unless `onError` shows it in a form. */
  async function run(action: () => Promise<unknown>, done: string, onError: (err: unknown) => void = (err) => showToast((err as Error).message, 'error')) {
    setBusy(true);
    let worked = false;
    try {
      await action();
      showToast(done);
      worked = true;
    } catch (err) {
      onError(err);
    }
    await refresh('/api/calendar/spots');
    setBusy(false);
    return worked;
  }

  function choosePeriod(id: string) {
    setPeriodId(id);
    setPicked(new Set());
  }

  async function sell(e: FormEvent) {
    e.preventDefault();
    setSaleError(null);
    const ok = await run(() => api<SpotOrderOut>(`${BASE}/orders`, {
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
    await run(() => api(cancelUrl(b), { method: 'POST', body: { refund, refund_ref: '' } }), 'Cancelled');
  }

  async function giveBack(reference: string) {
    await api(cancelUrl(refunding!.booking), { method: 'POST', body: { refund: true, refund_ref: reference } });
    showToast('Cancelled');
    await refresh('/api/calendar/spots');
  }

  const awaiting = orders.filter((o) => o.status === 'awaiting_payment');

  return (
    <>
      <div className="card">
        <div className="row">
          <div className="field">
            <label htmlFor="spot-orders-period">Season or show</label>
            <select id="spot-orders-period" value={periodId} onChange={(e) => choosePeriod(e.target.value)}>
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
          <LoadError what="Reservations" message={loadError} onRetry={reload} />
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
