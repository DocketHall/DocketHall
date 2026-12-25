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
import { api, formatMoney } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { useToast } from '../../core/toast.jsx';
import RequestChangesForm from './RequestChangesForm.jsx';
import type { PermitRecord } from './types.js';

const OPEN = ['pending', 'in_progress', 'revisions_required'];

/** The one thing staff should do next on a permit, or null when nothing is waiting on them. */
type NextStepPermit = Pick<PermitRecord, 'status' | 'workflow_steps' | 'fee_summary'>;

export function nextStep(permit: NextStepPermit) {
  const open = (permit.workflow_steps || []).filter((s) => OPEN.includes(s.status));
  const step = open.find((s) => s.status === 'in_progress') || open[0] || null;
  const dueCents = Number(permit.fee_summary?.balance_due_cents || 0) + Number(permit.fee_summary?.escrow_due_cents || 0);
  if (['submitted', 'under_review'].includes(permit.status)) {
    return open.length > 1 ? { kind: 'review', step, open: open.length } : { kind: 'approve', step, dueCents };
  }
  if (permit.status === 'needs_info') return { kind: 'waiting' };
  if (permit.status === 'approved') return dueCents > 0 ? { kind: 'payment', dueCents } : { kind: 'issue' };
  return null;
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

  const patch = (path: string, body: { status: string }) => api<P>(`/api/permits/${permit.id}${path}`, { method: 'PATCH', body: JSON.stringify(body) });
  const run = async (work: () => Promise<void>, done: string) => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await work();
      showToast(done, 'ok');
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };
  // Only offered when there is a step: a review has one, and approve() checks.
  const approveStep = async () => onUpdated(await patch(`/workflow/${next.step!.id}`, { status: 'approved' }));
  const approve = async () => {
    if (next.step) await approveStep();
    onUpdated(await patch('', { status: 'approved' }));
  };
  const setStatus = async (status: string) => onUpdated(await patch('', { status }));

  const who = next.step ? (next.step.assigned_to || next.step.department || 'unassigned') : '';
  const text = {
    review: `Review: ${next.step?.step_name} (${who}). ${next.open} steps are still open.`,
    approve: next.step
      ? `Last review step: ${next.step.step_name} (${who}).`
      : 'All review steps are finished.',
    waiting: 'Waiting for the applicant to make the requested changes.',
    payment: `Approved. ${formatMoney((next.dueCents || 0) / 100)} must be paid before the permit is issued.`,
    issue: 'Approved, with nothing left to pay. Ready to issue.',
  }[next.kind];

  return (
    <section className="card box-info" aria-label="Next step">
      <div className="between wraps">
        <div><strong>Next step:</strong> {text}</div>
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
          {['review', 'approve'].includes(next.kind) && !asking && (
            <button type="button" className="btn sm" onClick={() => setAsking(true)}>Ask Applicant for Changes</button>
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
