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

import React, { useId, useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import { formatCents } from '../../core/money.js';
import type { FormEvent } from 'react';
import type { StaffSpotBooking, StaffSpotOrder } from './types.js';
import { inSentence } from '../../core/words.js';

/**
 * Cancel one spot whose check or cash staff give back themselves. The refund's number is typed here, so it belongs to
 * this reservation alone.
 */
export default function RefundDialog({ order, booking, onRefund, onClose }: {
  order: StaffSpotOrder;
  booking: StaffSpotBooking;
  onRefund: (reference: string) => Promise<void>;
  onClose: () => void;
}) {
  const titleId = useId();
  const [reference, setReference] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onRefund(reference);
      onClose();
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <ModalDialog onClose={onClose} busy={busy} ariaLabelledBy={titleId} className="modal-backdrop top">
      <div className="modal-card sm">
        <div className="modal-header">
          <h2 id={titleId}>Cancel {booking.map_name} {booking.spot_label} for {order.buyer_name} and refund {formatCents(booking.price_cents)}?</h2>
        </div>
        <form className="form-stack" onSubmit={submit}>
          <Field label={order.payment_method === 'check' ? 'Refund check number' : 'Refund receipt number'}
            required
            hint={`Paid by ${inSentence('payment_method', order.payment_method)}. Give the money back yourself; this records it, and emails the buyer if they gave an address. The spot goes back on sale, and this cannot be undone.`}
          >
            <input name="refund_ref" maxLength={128} value={reference} onChange={(e) => setReference(e.target.value)} />
          </Field>
          <FormError error={error} />
          <div className="modal-footer">
            <CloseDialogButton>Keep reservation</CloseDialogButton>
            <BusyButton type="submit" className="btn danger" busy={busy}>Cancel and refund</BusyButton>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}
