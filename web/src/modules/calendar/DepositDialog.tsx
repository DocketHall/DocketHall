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

import { useId } from 'react';
import { useWatch } from 'react-hook-form';
import { amountError } from '../../core/amountFields.js';
import { api } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import { todayIso } from '../../core/cityTime.js';
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { withTold } from '../../core/mailStatus.js';
import ModalDialog from '../../core/ModalDialog.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import { formatCents, readCents } from '../../core/money.js';
import { useToast } from '../../core/toast.jsx';
import type { ReservationOut } from '../../core/apiTypes/index.js';
import type { Reservation } from './types.js';

/** Staff give the money back themselves, and say here how much, and why the city kept the rest. */
export default function DepositDialog({ reservation, onClose }: { reservation: Reservation; onClose: () => void }) {
  const titleId = useId();
  const showToast = useToast();
  const form = useAppForm({
    values: { returned_cents: formatCents(reservation.deposit_cents), reference: '', kept_reason: '', settled_on: todayIso() },
    send: async (values) => {
      const wrong = amountError({ returned_cents: values.returned_cents }, ['returned_cents']);
      if (wrong) throw wrong;
      return api<ReservationOut>(`/api/calendar/reservations/${reservation.id}/deposit`, { method: 'POST', body: values });
    },
    done: async (saved) => {
      showToast(withTold(`Recorded the deposit of ${reservation.reservation_number}`, saved), 'ok');
      onClose();
      await refresh('/api/calendar');
    },
  });
  const returned = readCents(useWatch({ control: form.control, name: 'returned_cents' }));
  const keepsSome = returned !== null && returned < reservation.deposit_cents;
  return (
    <ModalDialog ariaLabelledBy={titleId} onClose={onClose} busy={form.busy} className="modal-backdrop">
      <div className="modal-card sm">
        <ModalHeader id={titleId}>Deposit — {reservation.reservation_number}</ModalHeader>
        <Form of={form} className="form-stack">
          <p>{reservation.requester_name} paid a deposit of {formatCents(reservation.deposit_cents)}. Give the money back yourself. This only records it.</p>
          <Field label="Amount given back" hint="Enter 0 if the city keeps it all." required>
            <input inputMode="decimal" {...form.register('returned_cents')} />
          </Field>
          {returned !== 0 && (
            <Field label="Check or receipt number" required>
              <input maxLength={128} {...form.register('reference')} />
            </Field>
          )}
          {keepsSome && (
            <Field label="Why the city keeps money" hint="The renter reads this." required>
              <textarea rows={3} maxLength={1000} {...form.register('kept_reason')} />
            </Field>
          )}
          <Field label="Date" required>
            <input type="date" max={todayIso()} {...form.register('settled_on')} />
          </Field>
          <div className="actions actions-end">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Saving…' : 'Record deposit'}</BusyButton>
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}
