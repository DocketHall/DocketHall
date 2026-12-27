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
import { useLateContact, fillBlanks, loadKnownContact } from '../../core/contactPrefill.js';
import SpotPickStep from './SpotPickStep.jsx';
import { SpotSaleStatus, SpotSectionNotices } from './SpotSectionNotices.jsx';
import { CheckAndPayStep, EmailLinkStep, ReservedStep } from './SpotOrderSteps.jsx';
import { carryAnswers } from './spotReservationApi.js';
import { useReservationSteps } from './useReservationSteps.js';
import { useSpotLayout, useSpotPeriods, useStoredOrder } from './useSpotCatalog.js';
import { useSpotOrderActions } from './useSpotOrderActions.js';
import type { PickedSpot, PublicSpotOrder, ShownSpotOrder, SpotDraft } from './types.js';

export { carryAnswers };

const EMPTY_DRAFT: SpotDraft = { answers: {}, address: '', accepted: false, file: null };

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
  const [buyer, setBuyer] = useState(() => {
    const known = loadKnownContact(me);
    return { name: known.name, email: known.email, phone: known.phone };
  });
  useLateContact(me, ({ name, email, phone }) => setBuyer((typed) => fillBlanks(typed, { name, email, phone })));
  const [order, setOrder] = useState<ShownSpotOrder | null>(null);
  const [draft, setDraft] = useState(EMPTY_DRAFT);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const { chosenStep, error, setError, problem, setProblem, linkNote, setLinkNote, heading, goTo } = useReservationSteps();

  const period = periods?.find((p) => String(p.id) === String(periodId)) || null;
  const awaitingPayment = confirming && paymentChecks === 0;
  const step = stepOf(order, awaitingPayment, chosenStep);

  /** Show an order as the server last described it. The server counts the time, so a wrong clock here does no harm. */
  const showOrder = useCallback((o: PublicSpotOrder) => setOrder({ ...o, endsAt: Date.now() + o.hold_seconds_left * 1000 }), []);

  const dropOrder = useCallback(() => setOrder(null), []);
  useStoredOrder({ paymentChecks, loadPeriods, showOrder, dropOrder, setProblem, setNotice });
  const { layout, layoutError, loadLayout } = useSpotLayout(periodId, mapId, setPicked);
  const { lookAgain, run, hold, release, extend, sendDetails, payNow, payLater, reserveAnother } = useSpotOrderActions({
    order, setOrder, showOrder, periods, periodId, setPeriodId, picked, setPicked, buyer, draft, setDraft, emptyDraft: EMPTY_DRAFT,
    step, goTo, setBusy, setError, setProblem, setLinkNote, setNotice, loadLayout,
  });

  // Every step but 'pick' has an order, which the `!`s below rely on.
  const clock = order && <HoldClock order={order} busy={busy} onExtend={extend} onRunOut={lookAgain} />;

  return (
    <div className="card" id="spot-reservations">
      <h2>Reserve a Spot</h2>
      <SpotSectionNotices notice={notice} problem={problem} periodsError={periodsError} onRetry={loadPeriods} confirming={step === 'confirming'} />

      {step === 'reserved' && (
        <ReservedStep order={order!} headingRef={heading} error={error} busy={busy} onReserveAnother={reserveAnother} onRelease={release} />
      )}

      {step === 'link' && (
        <EmailLinkStep
          order={order!} headingRef={heading} clock={clock} linkNote={linkNote} error={error} busy={busy} onRelease={release}
          onOpened={() => run(() => lookAgain({ asked: true }))} onBackToPayment={() => goTo('check')}
        />
      )}

      {step === 'form' && (
        <ApplicationForm
          me={me} order={order!} draft={draft} setDraft={setDraft} busy={busy} error={error} headingRef={heading} clock={clock}
          onSubmit={sendDetails} onRelease={release}
        />
      )}

      {step === 'check' && (
        <CheckAndPayStep
          order={order!} headingRef={heading} clock={clock} stripeEnabled={stripeEnabled} error={error} busy={busy}
          onPayNow={payNow} onPayLater={payLater} onChangeDetails={() => goTo('form')} onRelease={release}
        />
      )}

      {step === 'pick' && <SpotSaleStatus periods={periods} periodsError={periodsError} notice={notice} />}
      {step === 'pick' && period && (
        <SpotPickStep
          me={me} stripeEnabled={stripeEnabled} headingRef={heading} periods={periods!} period={period} mapId={mapId} layout={layout}
          layoutError={layoutError} loadLayout={loadLayout} picked={picked} setPicked={setPicked} setMapId={setMapId} setPeriodId={setPeriodId}
          buyer={buyer} setBuyer={setBuyer} error={error} busy={busy} onHold={hold}
        />
      )}
    </div>
  );
}
