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

import React from 'react';
import { formatCents } from '../../core/money.js';
import { span } from './saleDates.js';
import { formatDateOnly } from '../../core/format.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import PayOnlineLink from './PayOnlineLink.jsx';
import type { ReactNode, Ref } from 'react';
import type { PublicSpotBooking, ShownSpotOrder } from './types.js';
import { pluralOf } from '../../core/words.js';

interface StepProps {
  order: ShownSpotOrder;
  headingRef: Ref<HTMLHeadingElement>;
  error: unknown;
  busy: boolean;
  onRelease: () => void;
}

function SpotNames({ bookings }: { bookings: PublicSpotBooking[] }) {
  return <ul>{bookings.map((b) => <li key={b.id}>{b.map_name}, spot {b.spot_label}</li>)}</ul>;
}

/** Reserved to be paid for later. */
export function ReservedStep({ order, headingRef, error, busy, onReserveAnother, onRelease }: StepProps & { onReserveAnother: () => void }) {
  const sale = order.period;
  return (
    <div className="form-stack">
      <h3 ref={headingRef}>Reserved. Pay {formatCents(order.total_cents)} by {formatDateOnly(order.pay_by)}</h3>
      <p>If you do not pay by then, the spot goes back on sale.</p>
      <SpotNames bookings={order.bookings} />
      <PayOnlineLink order={order} />
      {order.payment_url && <h4>Or pay another way</h4>}
      {sale.pay_later_instructions && <p className="keep-lines">{sale.pay_later_instructions}</p>}
      <p>Reference number: <strong>{order.order_number}</strong>. Keep it: it is how city hall finds your reservation.</p>
      <FormError error={error} />
      <div className="form-actions">
        <BusyButton className="btn primary" busy={busy} onClick={onReserveAnother}>Reserve another spot</BusyButton>
        <BusyButton className="btn" busy={busy} onClick={onRelease}>Cancel this reservation</BusyButton>
      </div>
    </div>
  );
}

/** Waiting for the buyer to open the emailed link that keeps their spots. */
export function EmailLinkStep({ order, headingRef, clock, linkNote, error, busy, onOpened, onBackToPayment, onRelease }: StepProps & {
  clock: ReactNode; linkNote: string; onOpened: () => void; onBackToPayment: () => void;
}) {
  return (
    <div className="form-stack">
      <h3 ref={headingRef}>Check your email to keep your spots</h3>
      {clock}
      <p>We sent a link to the address you gave. Open it and select Keep My Spots before the time runs out, or the spots go back on sale.</p>
      <SpotNames bookings={order.bookings} />
      {order.emails_payment_link && <p>After you keep your spots, we email you a link to pay online.</p>}
      <p>Reference number: <strong>{order.order_number}</strong></p>
      {linkNote && <p className="spot-note">{linkNote}</p>}
      <FormError error={error} />
      <div className="form-actions">
        <BusyButton className="btn primary" busy={busy} onClick={onOpened}>I opened the link</BusyButton>
        <BusyButton className="btn" busy={busy} onClick={onBackToPayment}>Go back to payment</BusyButton>
        <BusyButton className="btn" busy={busy} onClick={onRelease}>Release these spots</BusyButton>
      </div>
    </div>
  );
}

/** The last look at the reservation, with the ways to pay. */
export function CheckAndPayStep({ order, headingRef, clock, stripeEnabled, error, busy, onPayNow, onPayLater, onChangeDetails, onRelease }: StepProps & {
  clock: ReactNode; stripeEnabled: boolean; onPayNow: () => void; onPayLater: () => void; onChangeDetails: () => void;
}) {
  const sale = order.period;
  return (
    <div className="form-stack">
      <h3 ref={headingRef}>Check your reservation and pay</h3>
      {clock}
      <dl className="spot-summary">
        <dt>{pluralOf(order.bookings.length, 'Spot')}</dt>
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
        {stripeEnabled && <BusyButton className="btn primary" busy={busy} onClick={onPayNow}>Pay {formatCents(order.total_cents)} now</BusyButton>}
        {sale.pay_later_days > 0 && (
          <BusyButton className={`btn${stripeEnabled ? '' : ' primary'}`} busy={busy} onClick={onPayLater}>
            {order.online_payment
              ? `Pay ${formatCents(order.total_cents)} online or in person${order.emails_payment_link ? ' (we email you a payment link)' : ''}`
              : `I will pay ${formatCents(order.total_cents)} by check or in person`}
          </BusyButton>
        )}
        <BusyButton className="btn" busy={busy} onClick={onChangeDetails}>Change my details</BusyButton>
        <BusyButton className="btn" busy={busy} onClick={onRelease}>Release these spots</BusyButton>
      </div>
    </div>
  );
}
