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
import ApplicationForm from './ApplicationForm.jsx';
import HoldClock from './HoldClock.jsx';
import SpotPicker from './SpotPicker.jsx';
import { formatCents } from './SpotDiagram.jsx';
import ResidentsOnlyNote from './ResidentsOnlyNote.jsx';
import { periodToShow } from './periodToShow.js';
import { clockTime, span, wallDay } from './saleDates.js';
import { ApiError, formatApiError } from '../../core/api.js';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import { loadKnownContact, saveKnownContact } from '../../core/contactPrefill.js';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import LoadError from '../../core/LoadError.jsx';
import { isResident } from '../../core/savedAddresses.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { publicJson, startCheckout } from '../../public/publicJson.js';
import { publicRequest } from '../../core/publicRequest.js';
import PayOnlineLink from './PayOnlineLink.jsx';

const STORAGE_KEY = 'dockethall_spot_order';
const BASE = '/api/calendar/spots/public';
const EMPTY_DRAFT = { answers: {}, address: '', accepted: false, file: null };
const RAN_OUT = 'Your time ran out, so your spots went back on sale. What you typed is kept. Any of the spots that are still free are selected below: hold them again to go on.';

// What an action answers when the browser is on its way to another page, so nothing can be pressed twice.
const LEAVING = 'leaving';

const orderUrl = (number, step = '') => `${BASE}/orders/${encodeURIComponent(number)}${step}`;
const post = { method: 'POST', headers: { 'X-Requested-With': 'fetch' } };
const isUnpaid = (order) => order.status === 'held' || order.status === 'awaiting_payment';
const hasEnded = (err) => err.status === 404 || err.status === 409;

const readStored = () => {
  try { return sessionStorage.getItem(STORAGE_KEY) || ''; } catch { return ''; }
};
const store = (value) => {
  try {
    if (value) sessionStorage.setItem(STORAGE_KEY, value);
    else sessionStorage.removeItem(STORAGE_KEY);
  } catch { /* private browsing: the hold simply cannot be resumed */ }
};

/** Answers are kept by spot. A new spot takes over those of a spot that is no longer in the order. */
export function carryAnswers(answers, bookings) {
  const kept = new Set(bookings.map((b) => String(b.spot_id)));
  const spare = Object.entries(answers).filter(([id]) => !kept.has(id)).map(([, values]) => values);
  return Object.fromEntries(bookings.map((b) => [b.spot_id, answers[b.spot_id] || spare.shift() || {}]));
}

const returningFromPayment = () => new URLSearchParams(window.location.search).get('payment') === 'success';

function SpotNames({ bookings }) {
  return <ul>{bookings.map((b) => <li key={b.id}>{b.map_name}, spot {b.spot_label}</li>)}</ul>;
}

export default function SpotsPublicSection({ me = null, stripeEnabled = false, paymentChecks = 0, linkName = '' }) {
  // Back from checkout: show no payment form until the payment has been looked up.
  const [confirming] = useState(returningFromPayment);
  const [periods, setPeriods] = useState(null); // null until read
  const [periodsError, setPeriodsError] = useState('');
  const [periodId, setPeriodId] = useState('');
  const [mapId, setMapId] = useState('');
  const [layout, setLayout] = useState(null);
  const [layoutError, setLayoutError] = useState('');
  const [picked, setPicked] = useState(() => new Map());
  const [buyer, setBuyer] = useState(() => {
    const known = loadKnownContact(me);
    return { name: known.name, email: known.email, phone: known.phone };
  });
  const [order, setOrder] = useState(null);
  const [draft, setDraft] = useState(EMPTY_DRAFT);
  // 'form' or 'check' when the buyer chose to go there; '' follows from the order.
  const [chosenStep, setChosenStep] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null); // about the form on screen
  const [problem, setProblem] = useState(''); // about the reservation as a whole
  const [notice, setNotice] = useState('');
  const [linkNote, setLinkNote] = useState('');
  const layoutSeq = useRef(0);
  const sentFile = useRef({ number: '', file: null });

  // Each move to another step puts the focus on its heading. Opening the page does not.
  const [moves, setMoves] = useState(0);
  const heading = useViewFocus(moves || '');

  const period = periods?.find((p) => String(p.id) === String(periodId)) || null;
  const awaitingPayment = confirming && paymentChecks === 0;
  const step = !order ? 'pick'
    : awaitingPayment ? 'confirming'
      : order.status === 'awaiting_payment' ? 'reserved'
        : chosenStep || (order.needs_email_confirmation ? 'link' : order.details_complete ? 'check' : 'form');

  const goTo = useCallback((next) => {
    setChosenStep(next);
    setError(null);
    setProblem('');
    setLinkNote('');
    setMoves((n) => n + 1);
  }, []);

  /** Show an order as the server last described it. The server counts the time, so a wrong clock here does no harm. */
  const showOrder = useCallback((o) => setOrder({ ...o, endsAt: Date.now() + o.hold_seconds_left * 1000 }), []);

  const loadPeriods = useCallback(() => {
    setPeriodsError('');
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
      .catch((err) => setPeriodsError(err.message));
  }, [linkName]);

  useEffect(() => {
    loadPeriods();
    const number = readStored();
    if (number) {
      publicJson(orderUrl(number))
        .then((o) => {
          if (isUnpaid(o)) showOrder(o);
          else {
            store('');
            if (o.status === 'confirmed') setNotice(`Your reservation ${o.order_number} is confirmed.`);
          }
        })
        .catch((err) => {
          if (err.status === 404) store('');
          else setProblem(`Your reservation could not be looked up: ${err.message}`);
        });
    }
  }, [paymentChecks, loadPeriods, showOrder]);

  const loadLayout = useCallback(() => {
    if (!periodId || !mapId) return;
    const mine = ++layoutSeq.current;
    setLayoutError('');
    publicJson(`${BASE}/periods/${periodId}/maps/${mapId}`)
      .then((found) => {
        if (mine !== layoutSeq.current) return;
        setLayout(found);
        // A spot that somebody else took cannot stay selected.
        const gone = new Set(found.groups.flatMap((g) => g.spots).filter((s) => s.state !== 'open').map((s) => s.id));
        setPicked((prev) => ([...prev.keys()].some((id) => gone.has(id)) ? new Map([...prev].filter(([id]) => !gone.has(id))) : prev));
      })
      .catch((err) => { if (mine === layoutSeq.current) setLayoutError(err.message); });
  }, [periodId, mapId]);

  useEffect(() => { setLayout(null); loadLayout(); }, [loadLayout]);

  /** Back to choosing spots. */
  const leaveOrder = useCallback(() => {
    store('');
    setOrder(null);
    goTo('');
    loadLayout();
  }, [goTo, loadLayout]);

  /**
   * Look the order up again and show where it stands. Returns false when that could not be learned.
   * @param {{ asked?: boolean }} [opts] `asked` when the buyer says that they opened the emailed link.
   */
  const lookAgain = useCallback(async ({ asked = false } = {}) => {
    let o;
    try {
      o = await publicJson(orderUrl(order.order_number));
    } catch (err) {
      setProblem(`Your reservation could not be looked up: ${err.message}`);
      return false;
    }
    setProblem('');
    if (isUnpaid(o)) {
      showOrder(o);
      if (o.status !== order.status) goTo('');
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
      setDraft(EMPTY_DRAFT);
      setNotice(done);
      announce(done);
    } else {
      setProblem(RAN_OUT);
      if (periods?.some((p) => p.id === o.period.id && p.on_sale)) {
        setPeriodId(String(o.period.id));
        setPicked(new Map(order.bookings.map((b) => [b.spot_id, { id: b.spot_id, label: b.spot_label, price_cents: b.price_cents, mapName: b.map_name }])));
      }
    }
    return true;
  }, [order, periods, showOrder, goTo, leaveOrder]);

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

  const canPay = Boolean(period?.on_sale && (stripeEnabled || period.pay_later_days > 0));
  const canBuy = canPay && (!period.residents_only || isResident(me));
  const total = [...picked.values()].reduce((sum, s) => sum + s.price_cents, 0);

  function toggle(spot) {
    setPicked((prev) => {
      const next = new Map(prev);
      if (next.has(spot.id)) next.delete(spot.id);
      else next.set(spot.id, { ...spot, mapName: layout.name });
      return next;
    });
  }

  /** Run one request at a time. When the hold turns out to have ended, say so instead of showing the refusal. */
  async function run(action) {
    let leaving = false;
    setBusy(true);
    setError(null);
    try {
      leaving = await action() === LEAVING;
    } catch (err) {
      if (order && hasEnded(err)) {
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

  function hold(e) {
    e.preventDefault();
    setNotice('');
    run(async () => {
      const o = await publicJson(`${BASE}/orders`, {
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
      await publicJson(orderUrl(order.order_number), { method: 'DELETE', headers: { 'X-Requested-With': 'fetch' } });
    } catch (err) {
      if (!hasEnded(err)) throw err; // an expired hold is already released
    }
    setDraft((d) => ({ ...d, answers: {} }));
    leaveOrder();
  });

  const extend = () => run(async () => {
    const o = await publicJson(orderUrl(order.order_number, '/extend'), post);
    showOrder(o);
    announce(`Your spots are now held until ${clockTime(Date.now() + o.hold_seconds_left * 1000)}.`);
  });

  const sendDetails = () => run(async () => {
    const number = order.order_number;
    const answers = Object.fromEntries(order.bookings.map((b) => [b.id, draft.answers[b.spot_id] || {}]));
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
    await startCheckout('spot_order', order.id, order.order_number);
    return LEAVING;
  });

  const payLater = () => run(async () => {
    showOrder(await publicJson(orderUrl(order.order_number, '/pay-later'), post));
    goTo('');
  });

  function reserveAnother() {
    setDraft((d) => ({ ...d, answers: {} }));
    leaveOrder();
  }

  const clock = order && <HoldClock order={order} busy={busy} onExtend={extend} onRunOut={lookAgain} />;
  const sale = order?.period;
  const emailNeeded = Boolean(period?.email_required);

  return (
    <div className="card" id="spot-reservations">
      <h2>Reserve a Spot</h2>
      {notice && <p role="status">{notice}</p>}
      {problem && <div role="alert" className="error-msg">{problem}</div>}
      {periodsError && <LoadError message={`What is on sale could not be loaded: ${periodsError}`} onRetry={loadPeriods} />}

      {step === 'confirming' && <p role="status">Confirming your payment…</p>}

      {step === 'reserved' && (
        <div className="form-stack">
          <h3 ref={heading}>Reserved. Pay {formatCents(order.total_cents)} by {wallDay(order.pay_by)}</h3>
          <p>If you do not pay by then, the spot goes back on sale.</p>
          <SpotNames bookings={order.bookings} />
          <PayOnlineLink order={order} />
          {order.payment_url && <h4>Or pay another way</h4>}
          {sale.pay_later_instructions && <p className="keep-lines">{sale.pay_later_instructions}</p>}
          <p>Reference number: <strong>{order.order_number}</strong>. Keep it: it is how city hall finds your reservation.</p>
          <FormError error={error} />
          <div className="form-actions">
            <BusyButton className="btn primary" busy={busy} onClick={reserveAnother}>Reserve another spot</BusyButton>
            <BusyButton className="btn" busy={busy} onClick={release}>Cancel this reservation</BusyButton>
          </div>
        </div>
      )}

      {step === 'link' && (
        <div className="form-stack">
          <h3 ref={heading}>Check your email to keep your spots</h3>
          {clock}
          <p>We sent a link to the address you gave. Open it and select Keep My Spots before the time runs out, or the spots go back on sale.</p>
          <SpotNames bookings={order.bookings} />
          {order.emails_payment_link && <p>After you keep your spots, we email you a link to pay online.</p>}
          <p>Reference number: <strong>{order.order_number}</strong></p>
          {linkNote && <p className="spot-note">{linkNote}</p>}
          <FormError error={error} />
          <div className="form-actions">
            <BusyButton className="btn primary" busy={busy} onClick={() => run(() => lookAgain({ asked: true }))}>I opened the link</BusyButton>
            <BusyButton className="btn" busy={busy} onClick={() => goTo('check')}>Go back to payment</BusyButton>
            <BusyButton className="btn" busy={busy} onClick={release}>Release these spots</BusyButton>
          </div>
        </div>
      )}

      {step === 'form' && (
        <ApplicationForm
          me={me} order={order} draft={draft} setDraft={setDraft} busy={busy} error={error} headingRef={heading} clock={clock}
          onSubmit={sendDetails} onRelease={release}
        />
      )}

      {step === 'check' && (
        <div className="form-stack">
          <h3 ref={heading}>Check your reservation and pay</h3>
          {clock}
          <dl className="spot-summary">
            <dt>{order.bookings.length === 1 ? 'Spot' : 'Spots'}</dt>
            <dd>{order.bookings.map((b) => <div key={b.id}>{b.map_name}, spot {b.spot_label} ({formatCents(b.price_cents)})</div>)}</dd>
            <dt>For</dt>
            <dd>{sale.name}: {span(sale)}</dd>
            <dt>Total</dt>
            <dd><strong>{formatCents(order.total_cents)}</strong></dd>
            <dt>Reference number</dt>
            <dd>{order.order_number}</dd>
          </dl>
          {sale.pay_later_days > 0 && (
            <p className="field-hint">
              {order.online_payment
                ? `You have ${sale.pay_later_days} days to pay, online or in person.${order.emails_payment_link ? ' We email you a link to pay online, and the next screen has a button too.' : ' The next screen has a button to pay online.'} We may first email you a link to keep your spots.`
                : `Paying later: bring or drop off payment within ${sale.pay_later_days} days to keep your spot. We may email you a link to open first.`}
            </p>
          )}
          <FormError error={error} />
          <div className="form-actions">
            {stripeEnabled && <BusyButton className="btn primary" busy={busy} onClick={payNow}>Pay {formatCents(order.total_cents)} now</BusyButton>}
            {sale.pay_later_days > 0 && (
              <BusyButton className={`btn${stripeEnabled ? '' : ' primary'}`} busy={busy} onClick={payLater}>
                {order.online_payment
                  ? `Pay ${formatCents(order.total_cents)} online or in person${order.emails_payment_link ? ' (we email you a payment link)' : ''}`
                  : `I will pay ${formatCents(order.total_cents)} by check or in person`}
              </BusyButton>
            )}
            <BusyButton className="btn" busy={busy} onClick={() => goTo('form')}>Change my details</BusyButton>
            <BusyButton className="btn" busy={busy} onClick={release}>Release these spots</BusyButton>
          </div>
        </div>
      )}

      {step === 'pick' && !periods && !periodsError && <p className="muted" role="status">Loading what is on sale…</p>}
      {step === 'pick' && periods?.length === 0 && !notice && <p>Nothing is on sale here right now.</p>}
      {step === 'pick' && period && (
        <>
          <h3 ref={heading}>Choose your spots</h3>
          {period.residents_only && <ResidentsOnlyNote me={me} limit={period.household_limit} />}
          <SpotPicker
            periods={periods} period={period} mapId={mapId} layout={layout} layoutError={layoutError} onRetry={loadLayout}
            picked={picked} canBuy={canBuy} canPay={canPay} onToggle={toggle} onMap={setMapId}
            onPeriod={(id) => {
              setPeriodId(id);
              setMapId(String(periods.find((p) => String(p.id) === id).maps[0].id));
              setPicked(new Map());
            }}
          />
          {canBuy && (
            <p role="status">
              {picked.size
                ? `Selected: ${[...picked.values()].map((s) => `${s.mapName} ${s.label}`).join(', ')} · ${formatCents(total)}`
                : 'No spots selected yet.'}
            </p>
          )}
          {picked.size === 0 && <FormError error={error} />}
          {picked.size > 0 && (
            <form className="form-stack" onSubmit={hold} aria-label="Hold your spots">
              <Field label="Your name" required>
                <input name="name" maxLength={200} autoComplete="name" value={buyer.name} onChange={(e) => setBuyer({ ...buyer, name: e.target.value })} />
              </Field>
              <div className="field-row">
                <Field label="Email" required={emailNeeded} hint={emailNeeded ? 'If you pay later, we email you a link that keeps your spots.' : 'Give an email address or a phone number, so that we can reach you.'}>
                  <input name="email" type="email" maxLength={320} autoComplete="email" value={buyer.email} onChange={(e) => setBuyer({ ...buyer, email: e.target.value })} />
                </Field>
                <Field label="Phone" hint={emailNeeded ? undefined : 'With only a phone number, we cannot email you a confirmation.'}>
                  <input name="phone" type="tel" maxLength={128} autoComplete="tel" value={buyer.phone} onChange={(e) => setBuyer({ ...buyer, phone: e.target.value })} />
                </Field>
              </div>
              <FormError error={error} />
              <div className="form-actions">
                <BusyButton type="submit" className="btn primary" busy={busy}>Hold for {period.hold_minutes} minutes</BusyButton>
              </div>
            </form>
          )}
        </>
      )}
    </div>
  );
}
