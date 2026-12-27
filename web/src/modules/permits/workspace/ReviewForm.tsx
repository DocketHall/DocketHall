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


import React, { useState } from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError, { errorFields } from '../../../core/FormError.jsx';
import { api, formatMoney } from '../../../core/api.js';
import { formatStatusLabel } from '../../../core/StatusBadge.jsx';
import { issuanceIssuesFor, overrideNeedsReason } from './issuanceIssues.js';
import type { ChangeEvent } from 'react';
import type { ContractorCheck, PermitDetail, RecordForm, ShowToast } from '../detailTypes.js';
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
          aria-describedby={permit.status === 'revoked' ? 'permitdetailworkspace-status-hint' : undefined}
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
        {permit.status === 'revoked' && (
          <span id="permitdetailworkspace-status-hint" className="muted fine-print">The status of a revoked permit changes only by reinstating it.</span>
        )}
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

function ReadinessCheck({ issues, approving, overrideChecks, setOverrideChecks }: {
  issues: string[]; approving: boolean; overrideChecks: boolean; setOverrideChecks: (override: boolean) => void;
}) {
  return (
    <div role="alert" className="notice warning">
      <strong>{approving ? 'Approval Readiness Check:' : 'Issuance Readiness Check:'}</strong>
      <ul className="indented-list">
        {issues.map((iss, idx) => <li key={idx}>{iss}</li>)}
      </ul>
      <label className="check-label">
        <input type="checkbox" checked={overrideChecks} onChange={(e) => setOverrideChecks(e.target.checked)} />
        <span>{approving ? 'Override readiness checks and approve anyway' : 'Override readiness & compliance checks and issue anyway'}</span>
      </label>
    </div>
  );
}

/** Kept outside the warning above, which is announced again whenever its content changes. */
function OverrideReason({ reason, setReason }: { reason: string; setReason: (reason: string) => void }) {
  return (
    <div className="field form-block">
      <label htmlFor="permitdetailworkspace-override-reason">Reason for Override (required)</label>
      <textarea
        id="permitdetailworkspace-override-reason"
        name="override_reason"
        rows={2}
        maxLength={2000}
        aria-required="true"
        aria-describedby="permitdetailworkspace-override-reason-hint"
        value={reason}
        onChange={(e) => setReason(e.target.value)}
      />
      <span id="permitdetailworkspace-override-reason-hint" className="muted fine-print">Staff can read this. Applicants cannot.</span>
    </div>
  );
}

function UnpaidBalanceWarning({ balanceCents, overrideUnpaidBalance, setOverrideUnpaidBalance }: {
  balanceCents: number; overrideUnpaidBalance: boolean; setOverrideUnpaidBalance: (override: boolean) => void;
}) {
  return (
    <div role="alert" className="notice warning">
      <strong>Unpaid Balance Warning:</strong>{' '}
      Balance due of {formatMoney(balanceCents / 100)} remains unpaid.
      <div className="gap-above-sm">
        <label className="check-label">
          <input type="checkbox" checked={overrideUnpaidBalance} onChange={(e) => setOverrideUnpaidBalance(e.target.checked)} />
          <span>Override unpaid balance and close permit anyway</span>
        </label>
      </div>
    </div>
  );
}

/** Whether staff agreed to close the permit with these inspections unfinished. Other issues need a new answer. */
function useInspectionsOverride(permit: PermitDetail, status: string) {
  const [agreedTo, setAgreedTo] = useState('');
  const issues = (status === 'closed' && permit.status !== 'closed' && permit.closing_inspection_issues) || [];
  const key = `${permit.id}:${issues.join(' ')}`;
  const override = issues.length > 0 && agreedTo === key;
  return { issues, override, waiting: issues.length > 0 && !override, setOverride: (agreed: boolean) => setAgreedTo(agreed ? key : '') };
}

function UnfinishedInspectionsWarning({ issues, override, setOverride }: {
  issues: string[]; override: boolean; setOverride: (override: boolean) => void;
}) {
  if (!issues.length) return null;
  return (
    <div role="alert" className="notice warning">
      <strong>Unfinished Inspections:</strong>
      <ul className="indented-list">
        {issues.map((issue) => <li key={issue}>{issue}</li>)}
      </ul>
      <label className="check-label">
        <input type="checkbox" checked={override} onChange={(e) => setOverride(e.target.checked)} />
        <span>Override inspections and close permit anyway</span>
      </label>
    </div>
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
  amountDue?: string | null;
  contractorCheck?: ContractorCheck | null;
  inspectionsEnabled?: boolean;
  outstandingTags: Tags;
  setSendReviewOpen: (open: boolean) => void;
  overrideChecks: boolean;
  setOverrideChecks: (override: boolean) => void;
  overrideUnpaidBalance: boolean;
  setOverrideUnpaidBalance: (override: boolean) => void;
  overrideReason: string;
  setOverrideReason: (reason: string) => void;
}

const REASON_MISSING = 'Enter a reason for overriding the issuance checks.';

/** Whether to ask why. The server's word counts too, in case this screen did not know what holds the permit. */
function asksForReason({ permit, review, reviewError, contractorCheck, overrideChecks }: Review) {
  const { status } = review.form;
  if (!overrideChecks || !['approved', 'issued'].includes(status) || permit.status === status) return false;
  return overrideNeedsReason(permit, status, contractorCheck) || errorFields(reviewError).some((f) => f.name === 'override_reason');
}

async function saveReview(props: Review, overrideInspections: boolean) {
  const { permit, review, setReviewError, setBusy, onUpdated, showToast, overrideChecks, overrideUnpaidBalance, overrideReason } = props;
  setReviewError(null);
  const changed = review.changes();
  if (!Object.keys(changed).length) {
    showToast('No changes to save');
    return;
  }
  const needsReason = asksForReason(props);
  if (needsReason && !overrideReason.trim()) {
    setReviewError({ message: REASON_MISSING, detail: [{ loc: ['body', 'override_reason'], msg: REASON_MISSING }] });
    return;
  }
  setBusy(true);
  try {
    const updated = await api<PermitDetail>(`/api/permits/${permit.id}`, {
      method: 'PATCH',
      body: JSON.stringify({
        ...changed,
        ...(overrideChecks ? { override_compliance: true, override_gates: true } : {}),
        ...(needsReason ? { override_reason: overrideReason.trim() } : {}),
        ...(overrideUnpaidBalance ? { override_unpaid_balance: true } : {}),
        ...(overrideInspections ? { override_inspections: true } : {}),
      }),
    });
    review.markSaved();
    showToast(`Updated ${permit.permit_number}`, 'ok');
    onUpdated(updated);
  } catch (err) {
    setReviewError(err);
  } finally {
    setBusy(false);
  }
}

export default function ReviewForm(props: Review) {
  const {
    permit, review, reviewError, busy, amountDue, contractorCheck, inspectionsEnabled, outstandingTags, setSendReviewOpen,
    overrideChecks, setOverrideChecks, overrideUnpaidBalance, setOverrideUnpaidBalance, overrideReason, setOverrideReason,
  } = props;
  const { status, fee_amount: fee, payment_status: payStatus } = review.form;
  const setReview: SetReview = (key) => (e) => {
    const { value } = e.target;
    review.setForm((f) => ({ ...f, [key]: value }));
  };
  const issuanceIssues = issuanceIssuesFor({
    permit, status, fee, feeChanged: 'fee_amount' in review.changes(), payStatus, amountDue, contractorCheck,
  });
  // What a denied permit left unpaid is due again once it is closed instead.
  const balanceCents = Number(permit.fee_summary?.balance_due_cents || 0) + Number(permit.fee_summary?.not_collected_cents || 0);
  const unpaidClose = status === 'closed' && balanceCents > 0;
  const inspections = useInspectionsOverride(permit, status);
  const awaitingAsBuilt = status === 'closed' && permit.requires_as_built && permit.as_built_status !== 'approved';
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        saveReview(props, inspections.override);
      }}
    >
      <FormError error={reviewError} />
      <StatusAndReviewers permit={permit} status={status} setReview={setReview} outstandingTags={outstandingTags} setSendReviewOpen={setSendReviewOpen} />
      <FeeAndDates form={review.form} savedPayStatus={permit.payment_status} setReview={setReview} />
      {issuanceIssues.length > 0 && (
        <ReadinessCheck issues={issuanceIssues} approving={status === 'approved'} overrideChecks={overrideChecks} setOverrideChecks={setOverrideChecks} />
      )}
      {asksForReason(props) && <OverrideReason reason={overrideReason} setReason={setOverrideReason} />}
      {unpaidClose && (
        <UnpaidBalanceWarning balanceCents={balanceCents} overrideUnpaidBalance={overrideUnpaidBalance} setOverrideUnpaidBalance={setOverrideUnpaidBalance} />
      )}
      <UnfinishedInspectionsWarning {...inspections} />
      <NeverInspectedNote permit={permit} status={status} inspectionsEnabled={inspectionsEnabled} />
      <BusyButton
        type="submit"
        className="btn primary"
        title={awaitingAsBuilt ? 'Waiting on approved As-Built drawing.' : undefined}
        busy={
          busy
          || (issuanceIssues.length > 0 && !overrideChecks)
          || (unpaidClose && !overrideUnpaidBalance)
          || inspections.waiting
          || awaitingAsBuilt
        }
      >
        Save Review
      </BusyButton>
    </form>
  );
}
