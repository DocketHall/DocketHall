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

import { withTold } from '../../core/mailStatus.js';
import React, { useState } from 'react';
import { api, formatMoney } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { useToast } from '../../core/toast.jsx';
import { REVIEW_STATUSES } from './statuses.js';
import RequestChangesForm from './RequestChangesForm.jsx';
import type { PermitRecord } from './types.js';

type Emailed = { told?: string };

const OPEN = ['pending', 'in_progress', 'revisions_required'];

/** The one thing staff should do next on a permit, or null when nothing is waiting on them. */
type NextStepPermit = Pick<PermitRecord, 'status' | 'workflow_steps' | 'fee_summary' | 'unassessed_listed_fee' | 'fee_on_bill'>;

export function nextStep(permit: NextStepPermit) {
  const open = (permit.workflow_steps || []).filter((s) => OPEN.includes(s.status));
  const step = open.find((s) => s.status === 'in_progress') || open[0] || null;
  const dueCents = Number(permit.fee_summary?.balance_due_cents || 0) + Number(permit.fee_summary?.escrow_due_cents || 0);
  if (REVIEW_STATUSES.includes(permit.status)) {
    return open.length > 1 ? { kind: 'review', step, open: open.length } : { kind: 'approve', step, dueCents };
  }
  if (permit.status === 'needs_info') return { kind: 'waiting' };
  if (permit.status === 'approved') return dueCents > 0 ? { kind: 'payment', dueCents } : { kind: 'issue' };
  return null;
}

/** What the panel says is next. */
function nextStepText(next: NonNullable<ReturnType<typeof nextStep>>, unassessed: string, onBill: boolean) {
  const who = next.step ? (next.step.assigned_to || next.step.department || 'unassigned') : '';
  const nothingLeft = onBill ? 'Approved.' : 'Approved, with nothing left to pay.';
  return {
    review: `Review: ${next.step?.step_name} (${who}). ${next.open} steps are still open.`,
    approve: next.step
      ? `Last review step: ${next.step.step_name} (${who}).`
      : 'All review steps are finished.',
    waiting: 'Waiting for the applicant to make the requested changes.',
    payment: `Approved. ${formatMoney((next.dueCents || 0) / 100)} must be paid before the permit is issued.`,
    issue: unassessed ? nothingLeft : `${nothingLeft} Ready to issue.`,
  }[next.kind];
}

/** Staff panel at the top of a permit with the next action. */
interface PermitNextStepProps<P> {
  permit: NextStepPermit & Pick<PermitRecord, 'id' | 'review_notes'>;
  onUpdated: (permit: P) => void;
  onOpenFees: () => void;
}

export default function PermitNextStep<P = PermitRecord>({ permit, onUpdated, onOpenFees }: PermitNextStepProps<P>) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const showToast = useToast();
  const next = nextStep(permit);
  if (!next) return null;

  const patch = (path: string, body: { status: string; approves_step?: number }) => api<P & Emailed>(`/api/permits/${permit.id}${path}`, { method: 'PATCH', body: JSON.stringify(body) });
  const run = async (work: () => Promise<P & Emailed>, done: string) => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await work();
      onUpdated(updated);
      showToast(withTold(done, updated), 'ok');
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };
  // Only offered when there is a step.
  const approveStep = () => patch(`/workflow/${next.step!.id}`, { status: 'approved' });
  // One press is one change, so that nothing is saved when the server's question is answered with no.
  const approve = () => patch('', { status: 'approved', ...(next.step && { approves_step: next.step.id }) });
  const setStatus = (status: string) => patch('', { status });

  const unassessed = permit.unassessed_listed_fee || '';
  const text = nextStepText(next, unassessed, !!permit.fee_on_bill?.owed_cents);

  return (
    <section className="card box-info" aria-label="Next step">
      <div className="between wraps">
        <div>
          <strong>Next step:</strong> {text}
          {['approve', 'issue', 'waiting'].includes(next.kind) && ' The applicant is emailed when you go on.'}
          {unassessed && ` This item lists a fee of ${unassessed}, and none has been assessed. Add it under Fees & Escrow if it applies.`}
          {permit.fee_on_bill && ` ${permit.fee_on_bill.text}`}
        </div>
        <div className="actions">
          {next.kind === 'review' && (
            <BusyButton type="button" className="btn sm primary" busy={busy} onClick={() => run(approveStep, 'Step approved')}>Approve This Step</BusyButton>
          )}
          {next.kind === 'approve' && (
            <BusyButton type="button" className="btn sm primary" busy={busy} onClick={() => run(approve, 'Application approved')}>
              {next.dueCents! > 0 ? 'Approve and Request Payment' : 'Approve Application'}
            </BusyButton>
          )}
          {next.kind === 'payment' && (
            <button type="button" className="btn sm primary" onClick={onOpenFees}>Record Payment</button>
          )}
          {next.kind === 'issue' && (
            <BusyButton type="button" className="btn sm primary" busy={busy} onClick={() => run(() => setStatus('issued'), 'Permit issued')}>Issue Permit</BusyButton>
          )}
          {next.kind === 'waiting' && (
            <BusyButton type="button" className="btn sm" busy={busy} onClick={() => run(() => setStatus('under_review'), 'Review resumed')}>Resume Review</BusyButton>
          )}
          {/* It stays where it is once opened, so that no other button moves under the pointer. */}
          {['review', 'approve'].includes(next.kind) && (
            <button type="button" className="btn sm" aria-expanded={asking} onClick={() => setAsking((open) => !open)}>Ask Applicant for Changes</button>
          )}
        </div>
      </div>
      {next.kind === 'waiting' && permit.review_notes && (
        <div className="gap-around keep-lines">Requested: {permit.review_notes}</div>
      )}
      <FormError error={error} />
      {asking && ['review', 'approve'].includes(next.kind) && (
        <RequestChangesForm permit={permit} step={next.step} onUpdated={onUpdated} onClose={() => setAsking(false)} />
      )}
    </section>
  );
}
