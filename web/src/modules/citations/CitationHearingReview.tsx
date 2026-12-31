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

import React, { useRef } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { api } from '../../core/api.js';
import { amountToCents } from '../../core/billPayments.js';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { withTold } from '../../core/mailStatus.js';
import { centsToAmount } from '../../core/money.js';
import { useToast } from '../../core/toast.jsx';
import type { Ref } from 'react';
import type { BillOut } from '../../core/apiTypes/index.js';
import type { CitationBill } from './types.js';

const MAX_NOTES = 5000; // as the server allows

/** While contested, dispute_notes holds the resident's reason. Afterwards it holds the whole record. */
const contestReason = (citation: CitationBill) => (citation.dispute_status === 'contested' ? (citation.dispute_notes || '').trim() : '');
const withReason = (reason: string, decision: string) => `Resident: ${reason}\nDecision: ${decision}`;

/** How long a decision can be, so that it still fits in one field under the resident's reason. */
function decisionLimit(citation: CitationBill) {
  const reason = contestReason(citation);
  return reason ? Math.max(0, MAX_NOTES - withReason(reason, '').length) : MAX_NOTES;
}

export default function CitationHearingReview({ headingRef, citation, onClose }: {
  headingRef: Ref<HTMLHeadingElement>;
  citation: CitationBill;
  onClose: () => void;
}) {
  const showToast = useToast();
  const outcome = useRef<CitationBill['dispute_status']>('upheld');
  const form = useAppForm({
    values: {
      amount_due: centsToAmount(amountToCents(citation.amount_due)),
      // While contested, dispute_notes holds the resident's reason, which is not the city's decision.
      dispute_notes: citation.dispute_status === 'contested' ? '' : citation.dispute_notes || '',
    },
    send: (values) => {
      const payload: Partial<Pick<CitationBill, 'dispute_status' | 'dispute_notes' | 'payment_status' | 'amount_due'>> = { dispute_status: outcome.current };
      const notes = values.dispute_notes.trim();
      const reason = contestReason(citation);
      const { dispute_notes, amount_due } = citation; // kept since the form was opened
      if (!reason) {
        payload.dispute_notes = notes;
      } else if (notes) {
        // One field stores both, so keep the resident's reason above the decision.
        payload.dispute_notes = withReason(reason, notes);
      }
      if (outcome.current === 'dismissed') {
        payload.payment_status = 'waived';
      } else if (values.amount_due !== '' && amountToCents(values.amount_due) !== amountToCents(citation.amount_due)) {
        payload.amount_due = values.amount_due;
      }
      return api<BillOut>(`/api/payments/bills/${citation.id}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
        opened: { dispute_notes, amount_due },
      });
    },
    done: async (saved) => {
      showToast(
        withTold(`Citation ${citation.reference_number} ${outcome.current === 'dismissed' ? 'dismissed & waived' : 'upheld'}`, saved),
        'ok',
      );
      onClose();
      await refresh('/api/payments');
    },
  });

  function decide(decision: CitationBill['dispute_status']) {
    if (form.busy) return;
    outcome.current = decision;
    void form.submit();
  }

  // Not a <form>: Enter in the amount must not choose between the two decisions.
  return (
    <div className="card stack box-info">
      <div className="between">
        <h2 ref={headingRef} tabIndex={-1} className="large-text flush-bottom">
          Hearing Review: {citation.reference_number} ({citation.payer_name})
        </h2>
        <button type="button" className="btn sm" onClick={onClose}>
          Close
        </button>
      </div>
      <FormError error={form.error} fields={{ amount_due: 'contest-amount', dispute_notes: 'contest-notes' }} />
      <label>
        Adjusted Fine Amount ($)
        <input
          id="contest-amount"
          inputMode="decimal"
          {...form.register('amount_due')}
        />
      </label>
      {amountToCents(citation.amount_paid) > 0 && (
        <p className="flush">
          <strong>Already paid:</strong> {citation.amount_paid}. No decision gives this back by itself. To return money, use Refund in the Citations Ledger.
        </p>
      )}
      {citation.dispute_status === 'contested' && citation.dispute_notes && (
        <p className="flush keep-lines">
          <strong>Resident&rsquo;s reason:</strong> {citation.dispute_notes}
        </p>
      )}
      {(citation.dispute_contact_email || citation.dispute_contact_phone) && (
        <p className="flush">
          <strong>Reply to:</strong>{' '}
          {citation.dispute_contact_email && <a href={`mailto:${citation.dispute_contact_email}`}>{citation.dispute_contact_email}</a>}
          {citation.dispute_contact_email && citation.dispute_contact_phone && ' or '}
          {citation.dispute_contact_phone}
        </p>
      )}
      <p id="contest-emailed" className="field-hint flush">
        When you decide a contest, the person is emailed the decision, a changed amount and these notes, if there is an address.
      </p>
      <label>
        Hearing Decision &amp; Notes
        <textarea
          id="contest-notes"
          aria-describedby="contest-emailed"
          rows={3}
          maxLength={decisionLimit(citation)}
          placeholder="Record hearing findings, reduced fine rationale, or dismissal reason..."
          {...form.register('dispute_notes')}
        />
      </label>
      <div className="cluster">
        <BusyButton
          type="button"
          className="btn primary sm"
          busy={form.busy}
          onClick={() => decide('upheld')}
        >
          {form.busy ? 'Saving…' : 'Uphold Citation'}
        </BusyButton>
        <BusyButton
          type="button"
          className="btn sm"
          busy={form.busy}
          onClick={() => decide('dismissed')}
        >
          Dismiss &amp; Waive Citation
        </BusyButton>
      </div>
    </div>
  );
}
