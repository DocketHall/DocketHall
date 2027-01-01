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

import React, { useCallback, useState } from 'react';
import ApplicationForm from './ApplicationForm.jsx';
import HoldClock from './HoldClock.jsx';
import SpotPickStep from './SpotPickStep.jsx';
import { SpotSaleStatus, SpotSectionNotices } from './SpotSectionNotices.jsx';
import { CheckAndPayStep, EmailLinkStep, ReservedStep } from './SpotOrderSteps.jsx';
import { carryAnswers, store } from './spotReservationApi.js';
import { useLookOnReturn, useOrderLookup } from './useOrderLookup.js';
import { useReservationSteps } from './useReservationSteps.js';
import { useSpotLayout, useSpotPeriods, useStoredOrder } from './useSpotCatalog.js';
import { EMPTY_DRAFT, useDetailsForm, useHoldForm } from './useSpotForms.js';
import { useSpotOrderActions } from './useSpotOrderActions.js';
import type { loadKnownContact } from '../../core/contactPrefill.js';
import type { PickedSpot, PublicSpotOrder, ShownSpotOrder, SpotDraft } from './types.js';

export { carryAnswers };

const returningFromPayment = () => new URLSearchParams(window.location.search).get('payment') === 'success';

/** Which step of the reservation to show. */
function stepOf(order: ShownSpotOrder | null, awaitingPayment: boolean, chosenStep: string) {
  if (!order) return 'pick';
  if (awaitingPayment) return 'confirming';
  if (order.status === 'awaiting_payment') return 'reserved';
  if (chosenStep) return chosenStep;
  if (order.needs_email_confirmation) return 'link';
  return order.details_complete ? 'check' : 'form';
}

export default function SpotsPublicSection({ me = null, stripeEnabled = false, paymentChecks = 0, linkName = '' }: {
  me?: NonNullable<Parameters<typeof loadKnownContact>[0]> | null;
  stripeEnabled?: boolean;
  paymentChecks?: number;
  linkName?: string;
}) {
  // Back from checkout: show no payment form until the payment has been looked up.
  const [confirming] = useState(returningFromPayment);
  const { periods, periodsError, periodId, setPeriodId, mapId, setMapId, loadPeriods } = useSpotPeriods(linkName);
  const [picked, setPicked] = useState(() => new Map<number, PickedSpot>());
  const [order, setOrder] = useState<ShownSpotOrder | null>(null);
  const [draft, setDraft] = useState({ attempt: 0, values: EMPTY_DRAFT });
  const [notice, setNotice] = useState('');
  const { chosenStep, error, setError, problem, setProblem, linkNote, setLinkNote, heading, goTo } = useReservationSteps();

  const period = periods?.find((p) => String(p.id) === String(periodId)) || null;
  const awaitingPayment = confirming && paymentChecks === 0;
  const step = stepOf(order, awaitingPayment, chosenStep);

  /** Show an order as the server last described it. The server counts the time, so a wrong clock here does no harm. */
  const showOrder = useCallback((o: PublicSpotOrder) => setOrder({ ...o, endsAt: Date.now() + o.hold_seconds_left * 1000 }), []);

  const dropOrder = useCallback(() => setOrder(null), []);
  useStoredOrder({ paymentChecks, showOrder, dropOrder, setProblem, setNotice });
  const { layout, layoutError, loadLayout } = useSpotLayout(periodId, mapId, picked, setPicked);

  const startDraft = (values: SpotDraft) => setDraft((d) => ({ attempt: d.attempt + 1, values }));
  const { leaveOrder, lookAgain, hasRunOut } = useOrderLookup({
    order, showOrder, dropOrder, goTo, setProblem, setLinkNote,
    onConfirmed: (said) => {
      startDraft(EMPTY_DRAFT);
      setNotice(said);
    },
    onRanOut: (held, now) => {
      if (!periods?.some((p) => p.id === now.period.id && p.on_sale)) return;
      setPeriodId(String(now.period.id));
      setPicked(new Map(held.bookings.map((b) => [b.spot_id, { id: b.spot_id, label: b.spot_label, price_cents: b.price_cents, mapName: b.map_name }])));
    },
  });
  useLookOnReturn(step === 'link', lookAgain);

  const details = useDetailsForm({
    order, attempt: draft.attempt, values: draft.values, shown: step === 'form', hasRunOut,
    onSaved: (o) => {
      showOrder(o);
      goTo('check');
    },
  });
  const hold = useHoldForm({
    me, periodId, picked,
    onSending: () => setNotice(''),
    onHeld: (o) => {
      store(o.order_number);
      const { answers } = details.getValues();
      if (Object.keys(answers).length) details.set('answers', carryAnswers(answers, o.bookings));
      details.setError(null);
      showOrder(o);
      setPicked(new Map());
      goTo('');
    },
  });

  /** The other details stay for the next reservation, but the answers are about these spots. */
  const giveUpOrder = () => {
    startDraft({ ...details.getValues(), answers: {} });
    leaveOrder();
  };
  const actions = useSpotOrderActions({ order, showOrder, goTo, setError, hasRunOut, onReleased: giveUpOrder });
  const { release } = actions;
  const busy = actions.busy || details.busy;

  // Every step but 'pick' has an order, which the `!`s below rely on.
  const clock = order && <HoldClock order={order} busy={busy} onExtend={actions.extend} onRunOut={lookAgain} />;

  return (
    <div className="card" id="spot-reservations">
      <h2>Reserve a Spot</h2>
      <SpotSectionNotices notice={notice} problem={problem} periodsError={periodsError} onRetry={loadPeriods} confirming={step === 'confirming'} />

      {step === 'reserved' && (
        <ReservedStep order={order!} headingRef={heading} error={error} busy={busy} onReserveAnother={giveUpOrder} onRelease={release} />
      )}

      {step === 'link' && (
        <EmailLinkStep
          order={order!} headingRef={heading} clock={clock} linkNote={linkNote} error={error} busy={busy} onRelease={release}
          onOpened={() => actions.run(() => lookAgain({ asked: true }))} onBackToPayment={() => goTo('check')}
        />
      )}

      {step === 'form' && (
        <ApplicationForm
          me={me} order={order!} form={details} busy={busy} error={error} headingRef={heading} clock={clock} onRelease={release}
        />
      )}

      {step === 'check' && (
        <CheckAndPayStep
          order={order!} headingRef={heading} clock={clock} stripeEnabled={stripeEnabled} error={error} busy={busy}
          onPayNow={actions.payNow} onPayLater={actions.payLater} onChangeDetails={() => goTo('form')} onRelease={release}
        />
      )}

      {step === 'pick' && <SpotSaleStatus periods={periods} periodsError={periodsError} notice={notice} />}
      {step === 'pick' && period && (
        <SpotPickStep
          me={me} stripeEnabled={stripeEnabled} headingRef={heading} periods={periods!} period={period} mapId={mapId} layout={layout}
          layoutError={layoutError} loadLayout={loadLayout} picked={picked} setPicked={setPicked} setMapId={setMapId} setPeriodId={setPeriodId}
          form={hold}
        />
      )}
    </div>
  );
}
