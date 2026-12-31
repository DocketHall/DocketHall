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


import { useWatch } from 'react-hook-form';
import { withTold } from '../../../core/mailStatus.js';
import Tag from '../../../core/Tag.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import MoreDetails from '../../../core/MoreDetails.jsx';
import { api } from '../../../core/api.js';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import type { AppForm } from '../../../core/form.js';
import { useToast } from '../../../core/toast.jsx';
import type { PermitDetail } from '../detailTypes.js';
import { inWords } from '../../../core/words.js';
import WordOptions from '../../../core/WordOptions.jsx';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

const RARE_FIELDS = ['status', 'fee_amount', 'payment_status', 'expires_at', 'assessment_final_date'] as const;

const valuesOf = (permit: PermitDetail) => ({
  status: permit.status as string,
  fee_amount: permit.fee_amount || '',
  payment_status: permit.payment_status || 'unpaid',
  expires_at: permit.expires_at || '',
  assessment_final_date: permit.assessment_final_date || '',
  review_notes: permit.review_notes || '',
});

type ReviewValues = ReturnType<typeof valuesOf>;

type Tags = { id: number; label: string }[];

/** Statuses a permit can have that staff cannot move it to. The list offers one only while the permit has it. */
const KEPT_STATUSES = ['draft', 'revoked', 'expired', 'cancelled'];

/** For a correction, or a status that Next step does not offer. */
function StatusField({ permit, register }: { permit: PermitDetail; register: AppForm<ReviewValues>['register'] }) {
  return (
      <div className="field form-row">
        <label htmlFor="permitdetailworkspace-status">Status</label>
        <select
          id="permitdetailworkspace-status"
          {...register('status')}
          disabled={permit.status === 'revoked'}
          aria-describedby="permitdetailworkspace-status-hint"
        >
          {KEPT_STATUSES.includes(permit.status) && <option value={permit.status}>{inWords('permit_status', permit.status)}</option>}
          <WordOptions kind="permit_status" only={['submitted', 'under_review', 'needs_info', 'approved', 'issued', 'denied', 'closed']} />
          {permit.status !== 'denied' && <WordOptions kind="permit_status" only={['withdrawn']} />}
        </select>
        <span id="permitdetailworkspace-status-hint" className="muted fine-print">
          {permit.status === 'revoked' ? 'The status of a revoked permit changes only by reinstating it.' : 'Next step, above, is the usual way. Saving a new status emails the applicant.'}
        </span>
      </div>
  );
}

function ActiveReviewers({ permit, outstandingTags, onAddReviewer }: {
  permit: PermitDetail; outstandingTags: Tags; onAddReviewer: () => void;
}) {
  return (
      <div className="field form-row">
        <div className="field-label"><h2 className="plain-heading">Active Reviewers</h2></div>
        <div className="cluster-center">
          {outstandingTags.length > 0 ? outstandingTags.map((t) => (
            <Tag key={t.id} tone="info">
              {t.label}
            </Tag>
          )) : (
            <span className="muted">
              {permit.assigned_to || 'Unassigned'}
            </span>
          )}
          <button
            type="button"
            className="btn sm"
            onClick={onAddReviewer}
          >
            + Add Reviewer
          </button>
        </div>
      </div>
  );
}

function FeeAndDates({ savedPayStatus, register }: { savedPayStatus: string; register: AppForm<ReviewValues>['register'] }) {
  return (
    <>
      <div className="row form-row align-top">
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-assessed-fee">Assessed Fee</label>
          <input id="permitdetailworkspace-assessed-fee" placeholder="e.g. $150.00" {...register('fee_amount')} aria-describedby="permitdetailworkspace-assessed-fee-hint" />
          <span id="permitdetailworkspace-assessed-fee-hint" className="muted fine-print">Sets the total fee. Changes to itemized fees are recorded as adjustments.</span>
        </div>
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-payment-status">Payment Status</label>
          <select id="permitdetailworkspace-payment-status" {...register('payment_status')} aria-describedby="permitdetailworkspace-payment-status-hint">
            <WordOptions kind="payment_status" only={['unpaid', 'paid', 'waived', 'refunded'].filter((code) => code === savedPayStatus || code === 'unpaid' || code === 'waived')} />
          </select>
          <span id="permitdetailworkspace-payment-status-hint" className="muted fine-print">A permit shows as paid once payments under Fees &amp; Escrow cover the fee.</span>
        </div>
      </div>
      <div className="row form-row align-top">
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-expiration-date-optional">Expiration Date (optional)</label>
          <input id="permitdetailworkspace-expiration-date-optional" type="date" {...register('expires_at')} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-assessment-final-date">Assessment Final Date</label>
          <input id="permitdetailworkspace-assessment-final-date" type="date" {...register('assessment_final_date')} />
          <span className="muted fine-print">Sets the tax year for the property improvement.</span>
        </div>
      </div>
    </>
  );
}

/** Shown when a permit for work would close without a single visit. Some need none, so staff are told but not stopped. */
function NeverInspectedNote({ permit, status, inspectionsEnabled = true }: { permit: PermitDetail; status?: string; inspectionsEnabled?: boolean }) {
  if (status !== 'closed' || permit.status === 'closed' || !inspectionsEnabled) return null;
  if (permit.permit_kind !== 'construction' || permit.inspections?.length) return null;
  return <div role="alert" className="notice warning">No inspection was ever recorded for this permit. You can still close it.</div>;
}

/** The server asks before it goes past anything that holds the permit back (`holds.py`). */
export default function ReviewForm({ permit, within, inspectionsEnabled, outstandingTags, onAddReviewer, onUpdated }: {
  permit: PermitDetail; within: string; inspectionsEnabled?: boolean; outstandingTags: Tags; onAddReviewer: () => void; onUpdated: (permit: PermitDetail) => void;
}) {
  const showToast = useToast();
  const saved = valuesOf(permit);
  const form = useAppForm({
    values: saved,
    record: permit.id,
    within,
    send: async (_, { changes, opened }) => {
      if (!Object.keys(changes).length) {
        showToast('No changes to save');
        return NOT_SENT;
      }
      return api<PermitDetailOut>(`/api/permits/${permit.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened });
    },
    done: (updated) => {
      showToast(withTold(`Updated ${permit.permit_number}`, updated), 'ok');
      onUpdated(updated);
    },
  });
  const { register } = form;
  const typed = useWatch({ control: form.control });
  return (
    <Form of={form}>
      <ActiveReviewers permit={permit} outstandingTags={outstandingTags} onAddReviewer={onAddReviewer} />
      <div className="field form-block">
        <label htmlFor="permitdetailworkspace-review-notes-visible-to-appl">Review Notes (visible to applicant)</label>
        <textarea id="permitdetailworkspace-review-notes-visible-to-appl" rows={3} {...register('review_notes')} />
      </div>
      <MoreDetails
        label="More details (status, fee, dates)"
        open={RARE_FIELDS.some((name) => typed[name] !== saved[name])}
        error={form.error}
        fields={RARE_FIELDS}
      >
        <StatusField permit={permit} register={register} />
        <FeeAndDates savedPayStatus={permit.payment_status} register={register} />
      </MoreDetails>
      <NeverInspectedNote permit={permit} status={typed.status} inspectionsEnabled={inspectionsEnabled} />
      <BusyButton type="submit" className="btn primary" busy={form.busy}>Save Review</BusyButton>
    </Form>
  );
}
