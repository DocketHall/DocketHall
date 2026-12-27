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

import { useCallback, useEffect, useRef } from 'react';
import { clockTime } from './saleDates.js';
import { ApiError, formatApiError } from '../../core/api.js';
import { announce } from '../../core/announce.js';
import { saveKnownContact } from '../../core/contactPrefill.js';
import { publicJson, startCheckout } from '../../public/publicJson.js';
import { publicRequest } from '../../core/publicRequest.js';
import { HOLD_TOPIC, ORDERS_URL, carryAnswers, hasEnded, isUnpaid, orderUrl, post, store } from './spotReservationApi.js';
import type { Dispatch, FormEvent, SetStateAction } from 'react';
import type { PickedSpot, PublicSpotOrder, PublicSpotPeriod, ShownSpotOrder, SpotBuyer, SpotDraft } from './types.js';

const RAN_OUT = 'Your time ran out, so your spots went back on sale. What you typed is kept. Any of the spots that are still free are selected below: hold them again to go on.';

// What an action answers when the browser is on its way to another page, so nothing can be pressed twice.
const LEAVING = 'leaving';

/**
 * Everything a buyer can do with a reservation once they press a button. All but `hold` are offered only on
 * steps that have an order, which the `!`s rely on.
 */
interface OrderActionsOptions {
  order: ShownSpotOrder | null;
  setOrder: (order: ShownSpotOrder | null) => void;
  showOrder: (order: PublicSpotOrder) => void;
  periods: PublicSpotPeriod[] | null;
  periodId: string;
  setPeriodId: (id: string) => void;
  picked: Map<number, PickedSpot>;
  setPicked: (picked: Map<number, PickedSpot>) => void;
  buyer: SpotBuyer;
  draft: SpotDraft;
  setDraft: Dispatch<SetStateAction<SpotDraft>>;
  emptyDraft: SpotDraft;
  step: string;
  goTo: (step: string) => void;
  setBusy: (busy: boolean) => void;
  setError: (error: unknown) => void;
  setProblem: (problem: string) => void;
  setLinkNote: (note: string) => void;
  setNotice: (notice: string) => void;
  loadLayout: () => void;
}

export function useSpotOrderActions({
  order, setOrder, showOrder, periods, periodId, setPeriodId, picked, setPicked, buyer, draft, setDraft, emptyDraft,
  step, goTo, setBusy, setError, setProblem, setLinkNote, setNotice, loadLayout,
}: OrderActionsOptions) {
  const sentFile = useRef<{ number: string; file: File | null }>({ number: '', file: null });

  /** Back to choosing spots. */
  const leaveOrder = useCallback(() => {
    store('');
    setOrder(null);
    goTo('');
    loadLayout();
  }, [setOrder, goTo, loadLayout]);

  /**
   * Look the order up again and show where it stands. Returns false when that could not be learned.
   * `asked` when the buyer says that they opened the emailed link.
   */
  const lookAgain = useCallback(async ({ asked = false }: { asked?: boolean } = {}) => {
    let o: PublicSpotOrder;
    try {
      o = await publicJson(orderUrl(order!.order_number));
    } catch (err) {
      setProblem(`Your reservation could not be looked up: ${(err as Error).message}`);
      return false;
    }
    setProblem('');
    if (isUnpaid(o)) {
      showOrder(o);
      if (o.status !== order!.status) goTo('');
      else if (asked && o.needs_email_confirmation) {
        const note = 'We cannot see yet that the link was opened. Open it in the newest email from us, select Keep My Spots, then try again here. If there is no email, look in your spam folder.';
        setLinkNote(note);
        announce(note);
      }
      return true;
    }
    leaveOrder();
    if (o.status === 'confirmed') {
      const done = `Your reservation ${o.order_number} is confirmed.`;
      setDraft(emptyDraft);
      setNotice(done);
      announce(done);
    } else {
      setProblem(RAN_OUT);
      if (periods?.some((p) => p.id === o.period.id && p.on_sale)) {
        setPeriodId(String(o.period.id));
        setPicked(new Map(order!.bookings.map((b) => [b.spot_id, { id: b.spot_id, label: b.spot_label, price_cents: b.price_cents, mapName: b.map_name }])));
      }
    }
    return true;
  }, [order, periods, showOrder, goTo, leaveOrder, emptyDraft, setDraft, setLinkNote, setNotice, setPeriodId, setPicked, setProblem]);

  // The link opens in another tab or app: look again when the buyer comes back to this page.
  const waiting = step === 'link';
  const look = useRef(lookAgain);
  useEffect(() => { look.current = lookAgain; });
  useEffect(() => {
    if (!waiting) return undefined;
    const back = () => { look.current(); };
    window.addEventListener('focus', back);
    return () => window.removeEventListener('focus', back);
  }, [waiting]);

  /** Run one request at a time. When the hold turns out to have ended, say so instead of showing the refusal. */
  async function run(action: () => Promise<unknown>) {
    let leaving = false;
    setBusy(true);
    setError(null);
    try {
      leaving = await action() === LEAVING;
    } catch (err) {
      // The requests here throw ApiError, which has the status.
      if (order && hasEnded(err as ApiError)) {
        const o = await publicJson(orderUrl(order.order_number)).catch(() => null);
        if (o && !isUnpaid(o)) {
          await lookAgain();
          return;
        }
      }
      setError(err);
      if (!order) loadLayout();
    } finally {
      if (!leaving) setBusy(false);
    }
  }

  function hold(e: FormEvent) {
    e.preventDefault();
    setNotice('');
    run(async () => {
      const o = await publicJson(ORDERS_URL, {
        method: 'POST',
        body: JSON.stringify({ ...buyer, period_id: Number(periodId), spot_ids: [...picked.keys()] }),
      });
      saveKnownContact(buyer);
      store(o.order_number);
      setDraft((d) => ({ ...d, answers: carryAnswers(d.answers, o.bookings) }));
      showOrder(o);
      setPicked(new Map());
      goTo('');
    });
  }

  const release = () => run(async () => {
    try {
      await publicJson(orderUrl(order!.order_number), { method: 'DELETE', headers: { 'X-Requested-With': 'fetch' } });
    } catch (err) {
      if (!hasEnded(err as ApiError)) throw err; // an expired hold is already released
    }
    setDraft((d) => ({ ...d, answers: {} }));
    leaveOrder();
  });

  const extend = () => run(async () => {
    const o = await publicJson(orderUrl(order!.order_number, '/extend'), post);
    showOrder(o);
    announce(`Your spots are now held until ${clockTime(Date.now() + o.hold_seconds_left * 1000)}.`, { topic: HOLD_TOPIC });
  });

  const sendDetails = () => run(async () => {
    const number = order!.order_number;
    const answers = Object.fromEntries(order!.bookings.map((b) => [b.id, draft.answers[b.spot_id] || {}]));
    const body = new FormData();
    body.append('payload', JSON.stringify({ address: draft.address, waiver_accepted: draft.accepted, answers }));
    const alreadySent = sentFile.current.number === number && sentFile.current.file === draft.file;
    if (draft.file && !alreadySent) body.append('file', draft.file);
    const res = await publicRequest(orderUrl(number, '/details'), { method: 'POST', body });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new ApiError(formatApiError(data, 'Your application could not be saved'), res.status, data?.detail);
    sentFile.current = { number, file: draft.file };
    showOrder(data);
    goTo('check');
  });

  const payNow = () => run(async () => {
    await startCheckout('spot_order', order!.id, order!.order_number);
    return LEAVING;
  });

  const payLater = () => run(async () => {
    showOrder(await publicJson(orderUrl(order!.order_number, '/pay-later'), post));
    goTo('');
  });

  function reserveAnother() {
    setDraft((d) => ({ ...d, answers: {} }));
    leaveOrder();
  }

  return { lookAgain, run, hold, release, extend, sendDetails, payNow, payLater, reserveAnother };
}
