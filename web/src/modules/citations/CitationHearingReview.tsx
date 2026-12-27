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
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { amountToCents } from '../../core/billPayments.js';
import type { Ref } from 'react';
import type { CitationBill } from './types.js';

export default function CitationHearingReview({
  reviewHeadingRef,
  reviewing,
  setReviewing,
  resolveError,
  adjustedAmount,
  setAdjustedAmount,
  decisionLimit,
  resolutionNotes,
  setResolutionNotes,
  saving,
  resolveContest,
}: {
  reviewHeadingRef: Ref<HTMLHeadingElement>;
  reviewing: CitationBill;
  setReviewing: (citation: CitationBill | null) => void;
  resolveError: unknown;
  adjustedAmount: string;
  setAdjustedAmount: (amount: string) => void;
  decisionLimit: (citation: CitationBill) => number;
  resolutionNotes: string;
  setResolutionNotes: (notes: string) => void;
  saving: boolean;
  resolveContest: (outcome: CitationBill['dispute_status']) => void;
}) {
  return (
    <div className="card stack box-info">
      <div className="between">
        <h2 ref={reviewHeadingRef} tabIndex={-1} className="large-text flush-bottom">
          Hearing Review: {reviewing.reference_number} ({reviewing.payer_name})
        </h2>
        <button type="button" className="btn sm" onClick={() => setReviewing(null)}>
          Close
        </button>
      </div>
      <FormError error={resolveError} fields={{ amount_due: 'contest-amount', dispute_notes: 'contest-notes' }} />
      <label>
        Adjusted Fine Amount ($)
        <input
          id="contest-amount"
          inputMode="decimal"
          value={adjustedAmount}
          onChange={(e) => setAdjustedAmount(e.target.value)}
        />
      </label>
      {amountToCents(reviewing.amount_paid) > 0 && (
        <p className="flush">
          <strong>Already paid:</strong> {reviewing.amount_paid}. No decision gives this back by itself. To return money, use Refund in the Citations Ledger.
        </p>
      )}
      {reviewing.dispute_status === 'contested' && reviewing.dispute_notes && (
        <p className="flush keep-lines">
          <strong>Resident&rsquo;s reason:</strong> {reviewing.dispute_notes}
        </p>
      )}
      {(reviewing.dispute_contact_email || reviewing.dispute_contact_phone) && (
        <p className="flush">
          <strong>Reply to:</strong>{' '}
          {reviewing.dispute_contact_email && <a href={`mailto:${reviewing.dispute_contact_email}`}>{reviewing.dispute_contact_email}</a>}
          {reviewing.dispute_contact_email && reviewing.dispute_contact_phone && ' or '}
          {reviewing.dispute_contact_phone}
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
          maxLength={decisionLimit(reviewing)}
          value={resolutionNotes}
          onChange={(e) => setResolutionNotes(e.target.value)}
          placeholder="Record hearing findings, reduced fine rationale, or dismissal reason..."
        />
      </label>
      <div className="cluster">
        <BusyButton
          type="button"
          className="btn primary sm"
          busy={saving}
          onClick={() => resolveContest('upheld')}
        >
          {saving ? 'Saving…' : 'Uphold Citation'}
        </BusyButton>
        <BusyButton
          type="button"
          className="btn sm"
          busy={saving}
          onClick={() => resolveContest('dismissed')}
        >
          Dismiss &amp; Waive Citation
        </BusyButton>
      </div>
    </div>
  );
}
