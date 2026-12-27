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


import { withTold } from '../../../core/mailStatus.js';
import React from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { api } from '../../../core/api.js';
import { formatStatusLabel } from '../../../core/StatusBadge.jsx';
import type { ChangeEvent } from 'react';
import type { PermitDetail, RecordForm, ShowToast } from '../detailTypes.js';
import type { ReviewValues } from './usePermitForms.js';

type SetReview = (key: keyof ReviewValues) => (e: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => void;
type Tags = { id: number; label: string }[];

/** Statuses a permit can have that staff cannot move it to. The list offers one only while the permit has it. */
const KEPT_STATUSES = ['draft', 'revoked', 'expired', 'cancelled'];

function StatusAndReviewers({ permit, status, setReview, outstandingTags, setSendReviewOpen }: {
  permit: PermitDetail; status: string; setReview: SetReview; outstandingTags: Tags; setSendReviewOpen: (open: boolean) => void;
}) {
  return (
    <div className="row form-row align-top">
      <div className="field field-grow">
        <label htmlFor="permitdetailworkspace-status">Status</label>
        <select
          id="permitdetailworkspace-status"
          name="status"
          value={status}
          onChange={setReview('status')}
          disabled={permit.status === 'revoked'}
          aria-describedby="permitdetailworkspace-status-hint"
        >
          {KEPT_STATUSES.includes(permit.status) && <option value={permit.status}>{formatStatusLabel(permit.status)}</option>}
          <option value="submitted">Submitted</option>
          <option value="under_review">Under Review</option>
          <option value="needs_info">Needs Info</option>
          <option value="approved">Approved</option>
          <option value="issued">Issued</option>
          <option value="denied">Denied</option>
          <option value="closed">Closed</option>
          {permit.status !== 'denied' && <option value="withdrawn">Withdrawn</option>}
        </select>
        <span id="permitdetailworkspace-status-hint" className="muted fine-print">
          {permit.status === 'revoked' ? 'The status of a revoked permit changes only by reinstating it.' : 'Saving a new status emails the applicant.'}
        </span>
      </div>
      <div className="field field-grow">
        <div className="field-label"><h2 className="plain-heading">Active Reviewers</h2></div>
        <div className="cluster-center">
          {outstandingTags.length > 0 ? outstandingTags.map((t) => (
            <span key={t.id} className="badge review-tag">
              {t.label}
            </span>
          )) : (
            <span className="muted">
              {permit.assigned_to || 'Unassigned'}
            </span>
          )}
          <button
            type="button"
            className="btn sm"
            onClick={() => setSendReviewOpen(true)}
          >
            + Add Reviewer
          </button>
        </div>
      </div>
    </div>
  );
}

function FeeAndDates({ form, savedPayStatus, setReview }: { form: ReviewValues; savedPayStatus: string; setReview: SetReview }) {
  const { fee_amount: fee, payment_status: payStatus, expires_at: expiresAt, assessment_final_date: finalDate, review_notes: notes } = form;
  return (
    <>
      <div className="row form-row align-top">
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-assessed-fee">Assessed Fee</label>
          <input id="permitdetailworkspace-assessed-fee" placeholder="e.g. $150.00" name="fee_amount" value={fee} onChange={setReview('fee_amount')} aria-describedby="permitdetailworkspace-assessed-fee-hint" />
          <span id="permitdetailworkspace-assessed-fee-hint" className="muted fine-print">Sets the total fee. Changes to itemized fees are recorded as adjustments.</span>
        </div>
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-payment-status">Payment Status</label>
          <select id="permitdetailworkspace-payment-status" name="payment_status" value={payStatus} onChange={setReview('payment_status')} aria-describedby="permitdetailworkspace-payment-status-hint">
            <option value="unpaid">Unpaid</option>
            {savedPayStatus === 'paid' && <option value="paid">Paid</option>}
            <option value="waived">Waived</option>
            {savedPayStatus === 'refunded' && <option value="refunded">Refunded</option>}
          </select>
          <span id="permitdetailworkspace-payment-status-hint" className="muted fine-print">A permit shows as paid once payments under Fees &amp; Escrow cover the fee.</span>
        </div>
      </div>
      <div className="row form-row align-top">
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-expiration-date-optional">Expiration Date (optional)</label>
          <input id="permitdetailworkspace-expiration-date-optional" type="date" name="expires_at" value={expiresAt} onChange={setReview('expires_at')} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-assessment-final-date">Assessment Final Date</label>
          <input id="permitdetailworkspace-assessment-final-date" type="date" value={finalDate} onChange={setReview('assessment_final_date')} />
          <span className="muted fine-print">Sets the tax year for the property improvement.</span>
        </div>
      </div>
      <div className="field form-block">
        <label htmlFor="permitdetailworkspace-review-notes-visible-to-appl">Review Notes (visible to applicant)</label>
        <textarea id="permitdetailworkspace-review-notes-visible-to-appl" rows={3} name="review_notes" value={notes} onChange={setReview('review_notes')} />
      </div>
    </>
  );
}

/** Shown when a permit for work would close without a single visit. Some need none, so staff are told but not stopped. */
function NeverInspectedNote({ permit, status, inspectionsEnabled = true }: { permit: PermitDetail; status: string; inspectionsEnabled?: boolean }) {
  if (status !== 'closed' || permit.status === 'closed' || !inspectionsEnabled) return null;
  if (permit.permit_kind !== 'construction' || permit.inspections?.length) return null;
  return <div role="alert" className="notice warning">No inspection was ever recorded for this permit. You can still close it.</div>;
}

interface Review {
  permit: PermitDetail;
  review: RecordForm<ReviewValues>;
  reviewError: unknown;
  setReviewError: (error: unknown) => void;
  busy: boolean;
  setBusy: (busy: boolean) => void;
  onUpdated: (permit: PermitDetail) => void;
  showToast: ShowToast;
  inspectionsEnabled?: boolean;
  outstandingTags: Tags;
  setSendReviewOpen: (open: boolean) => void;
}

/** The server asks before it goes past anything that holds the permit back (`holds.py`). */
async function saveReview({ permit, review, setReviewError, setBusy, onUpdated, showToast }: Review) {
  setReviewError(null);
  const changed = review.changes();
  if (!Object.keys(changed).length) {
    showToast('No changes to save');
    return;
  }
  setBusy(true);
  try {
    const updated = await api<PermitDetail>(`/api/permits/${permit.id}`, { method: 'PATCH', body: JSON.stringify(changed) });
    review.markSaved();
    showToast(withTold(`Updated ${permit.permit_number}`, updated), 'ok');
    onUpdated(updated);
  } catch (err) {
    setReviewError(err);
  } finally {
    setBusy(false);
  }
}

export default function ReviewForm(props: Review) {
  const { permit, review, reviewError, busy, inspectionsEnabled, outstandingTags, setSendReviewOpen } = props;
  const { status } = review.form;
  const setReview: SetReview = (key) => (e) => {
    const { value } = e.target;
    review.setForm((f) => ({ ...f, [key]: value }));
  };
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        saveReview(props);
      }}
    >
      <FormError error={reviewError} />
      <StatusAndReviewers permit={permit} status={status} setReview={setReview} outstandingTags={outstandingTags} setSendReviewOpen={setSendReviewOpen} />
      <FeeAndDates form={review.form} savedPayStatus={permit.payment_status} setReview={setReview} />
      <NeverInspectedNote permit={permit} status={status} inspectionsEnabled={inspectionsEnabled} />
      <BusyButton type="submit" className="btn primary" busy={busy}>Save Review</BusyButton>
    </form>
  );
}
