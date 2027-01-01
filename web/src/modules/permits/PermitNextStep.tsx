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
import DecideBy from './DecideBy.jsx';
import TellApplicantForm from './TellApplicantForm.jsx';
import WhatIsLeft, { useWhatIsLeft } from './WhatIsLeft.jsx';
import { isPastVisit } from './visitDays.js';
import RequestChangesForm from './RequestChangesForm.jsx';
import { counted } from '../../core/words.js';
import type { PermitDetail, WorkflowStep } from './detailTypes.js';
import type { PermitDetailOut } from '../../core/apiTypes/index.js';

const OPEN = ['pending', 'in_progress', 'revisions_required'];

type NextStepPermit = Pick<PermitDetail,
  'status' | 'workflow_steps' | 'fee_summary' | 'unassessed_listed_fee' | 'fee_on_bill' | 'permit_kind' | 'inspections' | 'as_built_status'
  | 'certificate_of_occupancy' | 'closing_inspection_issues'>;

export interface NextStep {
  kind: 'review' | 'approve' | 'waiting' | 'payment' | 'issue' | 'visits' | 'results' | 'as_built' | 'close';
  step?: WorkflowStep | null;
  open?: number;
  dueCents?: number;
  /** How many visits it is about. */
  visits?: number;
}

/** The viewer's own step comes before one that somebody else has. */
function stepFor(open: WorkflowStep[], username: string) {
  const active = open.filter((s) => s.status === 'in_progress');
  return active.find((s) => username && s.assigned_to === username) || active[0] || open[0] || null;
}

/** After issue: the visits, the as-built drawings, then closing. A license just runs out. */
function afterIssue(permit: NextStepPermit, inspectionsEnabled: boolean): NextStep | null {
  if (permit.permit_kind === 'annual_license') return null;
  const visits = inspectionsEnabled ? permit.inspections || [] : [];
  const requested = visits.filter((v) => v.state === 'requested').length;
  if (requested) return { kind: 'visits', visits: requested };
  const past = visits.filter(isPastVisit).length;
  if (past) return { kind: 'results', visits: past };
  if (permit.as_built_status === 'under_review') return { kind: 'as_built' };
  // CloseoutNotice offers to close it then.
  if (inspectionsEnabled && ['passed', 'costs_unpaid'].includes(permit.certificate_of_occupancy) && !permit.closing_inspection_issues?.length) return null;
  return { kind: 'close' };
}

/** The one thing staff should do next on a permit, or null when nothing is waiting on them. */
export function nextStep(permit: NextStepPermit, username = '', inspectionsEnabled = true): NextStep | null {
  const open = (permit.workflow_steps || []).filter((s) => OPEN.includes(s.status));
  const step = stepFor(open, username);
  const dueCents = Number(permit.fee_summary?.balance_due_cents || 0) + Number(permit.fee_summary?.escrow_due_cents || 0);
  if (REVIEW_STATUSES.includes(permit.status)) {
    return open.length > 1 ? { kind: 'review', step, open: open.length } : { kind: 'approve', step, dueCents };
  }
  if (permit.status === 'needs_info') return { kind: 'waiting' };
  if (permit.status === 'approved') return dueCents > 0 ? { kind: 'payment', dueCents } : { kind: 'issue' };
  return permit.status === 'issued' ? afterIssue(permit, inspectionsEnabled) : null;
}

/** What the panel says is next. `clear` is false while something stands in the way, or it is not known yet. */
function nextStepText(next: NextStep, permit: NextStepPermit, clear: boolean) {
  const who = next.step ? (next.step.assigned_to || next.step.department || 'unassigned') : '';
  const nothingLeft = permit.fee_on_bill?.owed_cents ? 'Approved.' : 'Approved, with nothing left to pay.';
  const visits = counted(next.visits || 0, 'inspection');
  return {
    review: `Review: ${next.step?.step_name} (${who}). ${next.open} steps are still open.`,
    approve: next.step
      ? `Last review step: ${next.step.step_name} (${who}).`
      : 'All review steps are finished.',
    waiting: 'Waiting for the applicant to make the requested changes.',
    payment: `Approved. ${formatMoney((next.dueCents || 0) / 100)} must be paid before the permit is issued.`,
    issue: permit.unassessed_listed_fee || !clear ? nothingLeft : `${nothingLeft} Ready to issue.`,
    visits: `The applicant asked for ${visits}. Confirm the day.`,
    results: `${visits} ${next.visits === 1 ? 'has' : 'have'} no result yet, and the day has passed.`,
    as_built: 'The as-built drawings wait for a decision, below.',
    close: permit.inspections?.length ? 'Issued. Close it when the work is done.' : 'Issued. No inspection is recorded. Close it when the work is done.',
  }[next.kind];
}

const LATER: NextStep['kind'][] = ['visits', 'results', 'as_built', 'close'];

interface PermitNextStepProps {
  permit: NextStepPermit & Pick<PermitDetail, 'id' | 'review_notes' | 'statutory_clock' | 'applicant_email'>;
  /** The address its forms are kept under. */
  within?: string;
  username?: string;
  inspectionsEnabled?: boolean;
  onUpdated: (permit: PermitDetail) => void;
  onOpenFees: () => void;
  onOpenTab: (tab: string) => void;
}

/** Staff panel at the top of a permit: when to decide by, the next action, and everything in the way of it. */
export default function PermitNextStep({ permit, username = '', inspectionsEnabled = true, onUpdated, onOpenFees, onOpenTab }: PermitNextStepProps) {
  const next = nextStep(permit, username, inspectionsEnabled);
  return next && <NextStepPanel next={next} permit={permit} onUpdated={onUpdated} onOpenFees={onOpenFees} onOpenTab={onOpenTab} />;
}

interface GoOnProps {
  next: NextStep;
  /** The classes of a button that something may stand in the way of. */
  go: string;
  busy: boolean;
  approveStep: () => void;
  approve: () => void;
  setStatus: (status: string, done: string) => void;
  onOpenFees: () => void;
  onOpenTab: (tab: string) => void;
}

/** The button for the next step. */
function GoOn({ next, go, busy, approveStep, approve, setStatus, onOpenFees, onOpenTab }: GoOnProps) {
  switch (next.kind) {
    case 'review':
      return <BusyButton type="button" className="btn sm primary" busy={busy} onClick={approveStep}>Approve This Step</BusyButton>;
    case 'approve':
      return (
        <BusyButton type="button" className={go} busy={busy} onClick={approve}>
          {next.dueCents! > 0 ? 'Approve and Request Payment' : 'Approve Application'}
        </BusyButton>
      );
    case 'payment':
      return <button type="button" className="btn sm primary" onClick={onOpenFees}>Record Payment</button>;
    case 'issue':
      return <BusyButton type="button" className={go} busy={busy} onClick={() => setStatus('issued', 'Permit issued')}>Issue Permit</BusyButton>;
    case 'waiting':
      return <BusyButton type="button" className="btn sm" busy={busy} onClick={() => setStatus('under_review', 'Review resumed')}>Resume Review</BusyButton>;
    case 'visits':
    case 'results':
      return <button type="button" className="btn sm primary" onClick={() => onOpenTab('inspections')}>Go to Inspections</button>;
    case 'close':
      return <BusyButton type="button" className="btn sm" busy={busy} onClick={() => setStatus('closed', 'Permit closed')}>Close Permit</BusyButton>;
    default: // the as-built drawings have buttons of their own
      return null;
  }
}

function NextStepPanel({ next, permit, within, onUpdated, onOpenFees, onOpenTab }: Omit<PermitNextStepProps, 'username' | 'inspectionsEnabled'> & { next: NextStep }) {
  const [asking, setAsking] = useState<'' | 'changes' | 'deny'>('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const showToast = useToast();
  const left = useWhatIsLeft(permit);
  const clear = left.answer?.left?.length === 0;
  // What is in the way comes first, so the button that goes past it does not stand out.
  const go = `btn sm${left.answer?.left?.length ? '' : ' primary'}`;

  const patch = (path: string, body: { status: string; approves_step?: number; review_notes?: string }) => api<PermitDetailOut>(`/api/permits/${permit.id}${path}`, { method: 'PATCH', body: JSON.stringify(body) });
  const run = async (work: () => Promise<PermitDetail>, done: string) => {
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
  const toggle = (what: 'changes' | 'deny') => setAsking((now) => (now === what ? '' : what));

  const unassessed = LATER.includes(next.kind) ? '' : permit.unassessed_listed_fee || '';
  const reviewing = ['review', 'approve'].includes(next.kind);

  return (
    <section className="card box-info" aria-label="Next step">
      <DecideBy permit={permit} within={within} onUpdated={onUpdated} onChange={() => onOpenTab('planning')} />
      <div className="between wraps">
        <div>
          <strong>Next step</strong>: {nextStepText(next, permit, clear)}
          {['approve', 'issue', 'waiting'].includes(next.kind) && (permit.applicant_email
            ? ' The applicant is emailed when you go on.'
            : ' No email address was given, so tell the applicant yourself.')}
          {unassessed && ` This item lists a fee of ${unassessed}, and none has been assessed. Add it under Fees & Escrow if it applies.`}
          {permit.fee_on_bill && ` ${permit.fee_on_bill.text}`}
        </div>
        <div className="actions">
          <GoOn next={next} go={go} busy={busy} approveStep={() => run(approveStep, 'Step approved')} approve={() => run(approve, 'Application approved')} setStatus={(status, done) => run(() => setStatus(status), done)} onOpenFees={onOpenFees} onOpenTab={onOpenTab} />
          {/* They stay where they are once opened, so that no other button moves under the pointer. */}
          {reviewing && (
            <>
              <button type="button" className="btn sm" aria-expanded={asking === 'changes'} onClick={() => toggle('changes')}>Ask Applicant for Changes</button>
              <button type="button" className="btn sm" aria-expanded={asking === 'deny'} onClick={() => toggle('deny')}>Deny Application</button>
            </>
          )}
        </div>
      </div>
      {next.kind === 'waiting' && permit.review_notes && (
        <div className="gap-around keep-lines">Requested: {permit.review_notes}</div>
      )}
      <WhatIsLeft {...left} onOpenTab={onOpenTab} />
      <FormError error={error} />
      {asking === 'changes' && reviewing && (
        <RequestChangesForm permit={permit} within={within} step={next.step} onUpdated={onUpdated} onClose={() => setAsking('')} />
      )}
      {asking === 'deny' && reviewing && (
        <TellApplicantForm<PermitDetail>
          within={within}
          question="Why is the application denied?"
          button="Deny Application"
          done="Application denied"
          save={(text) => patch('', { status: 'denied', review_notes: text })}
          onUpdated={onUpdated}
          onClose={() => setAsking('')}
        />
      )}
    </section>
  );
}
