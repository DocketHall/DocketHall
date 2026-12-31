import React from 'react';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import ApplicantChangesPanel from '../ApplicantChangesPanel.jsx';
import { timeLeft } from '../decisionDeadline.js';
import PermitNextStep, { nextStep } from '../PermitNextStep.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));

const step = (id, status) => ({ id, status, step_name: `Step ${id}`, department: '', assigned_to: 'pat' });
/** What was saved. The panel also asks what is left. */
const bodies = () => mockApi.mock.calls.filter(([, opts]) => opts?.method).map(([path, opts]) => [path, opts.body ? JSON.parse(opts.body) : null]);

beforeEach(() => {
  mockApi.mockReset();
  answer = { target: 'approved', left: [] };
  mockApi.mockImplementation((path, opts) => Promise.resolve(opts?.method ? {} : answer));
});

let answer;
const show = (permit, props = {}) => render(<PermitNextStep permit={{ id: 5, workflow_steps: [], ...permit }} onUpdated={vi.fn()} onOpenFees={vi.fn()} onOpenTab={vi.fn()} {...props} />);
const panel = () => screen.getByRole('region', { name: 'Next step' });

describe('staff next step', () => {
  it('says whether the applicant hears of it by email', async () => {
    show({ status: 'approved', applicant_email: 'pat@example.com' });
    await waitFor(() => expect(panel()).toHaveTextContent('The applicant is emailed when you go on.'));
    cleanup();
    show({ status: 'approved', applicant_email: '' });
    await waitFor(() => expect(panel()).toHaveTextContent('No email address was given, so tell the applicant yourself.'));
    expect(panel()).not.toHaveTextContent('is emailed');
  });

  it('follows a permit from review to issuance', () => {
    const due = { balance_due_cents: 5000 };
    expect(nextStep({ status: 'submitted', workflow_steps: [step(1, 'in_progress'), step(2, 'pending')] })).toMatchObject({ kind: 'review', step: { id: 1 } });
    expect(nextStep({ status: 'under_review', workflow_steps: [step(1, 'approved'), step(2, 'in_progress')] })).toMatchObject({ kind: 'approve', step: { id: 2 } });
    expect(nextStep({ status: 'needs_info' }).kind).toBe('waiting');
    expect(nextStep({ status: 'approved', fee_summary: due }).kind).toBe('payment');
    expect(nextStep({ status: 'approved' }).kind).toBe('issue');
    expect(nextStep({ status: 'closed' })).toBeNull();
  });

  it('finishes the last step and approves the permit with one click', async () => {
    render(<PermitNextStep permit={{ id: 5, status: 'under_review', workflow_steps: [step(2, 'in_progress')], fee_summary: { balance_due_cents: 5000 } }} onUpdated={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: 'Approve and Request Payment' }));
    await waitFor(() => expect(bodies()).toEqual([
      ['/api/permits/5', { status: 'approved', approves_step: 2 }],
    ]));
  });

  it('says when the listed fee has not been assessed', () => {
    render(<PermitNextStep permit={{ id: 5, status: 'approved', workflow_steps: [], unassessed_listed_fee: '$100.00' }} onUpdated={vi.fn()} />);
    expect(screen.getByText(/This item lists a fee of \$100\.00, and none has been assessed\./)).toBeInTheDocument();
    expect(screen.queryByText(/Ready to issue/)).toBeNull();
  });

  it.each([[8000, 'Approved. Ready to issue.'], [0, 'Approved, with nothing left to pay. Ready to issue.']])('names the bill that the fee is on, with %i cents owed', async (owed, says) => {
    const text = 'The fee is on bill REN-LIC-7-2030, and so on.';
    render(<PermitNextStep permit={{ id: 5, status: 'approved', workflow_steps: [], fee_on_bill: { owed_cents: owed, text } }} onUpdated={vi.fn()} />);
    const box = screen.getByRole('region', { name: 'Next step' });
    expect(box).toHaveTextContent(text);
    await waitFor(() => expect(box).toHaveTextContent(says));
    expect(box).not.toHaveTextContent('Add it under');
  });

  it('lets the step send its own email when more steps wait', async () => {
    render(<PermitNextStep permit={{ id: 5, status: 'under_review', workflow_steps: [step(1, 'in_progress'), step(2, 'pending')] }} onUpdated={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: /^Approve/ }));
    await waitFor(() => expect(bodies()).toEqual([['/api/permits/5/workflow/1', { status: 'approved' }]]));
  });

  it('asks the applicant for changes with a message', async () => {
    render(<PermitNextStep permit={{ id: 5, status: 'submitted', workflow_steps: [step(1, 'in_progress')] }} onUpdated={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: 'Ask Applicant for Changes' }));
    fireEvent.change(screen.getByLabelText(/What must the applicant change/), { target: { value: 'Add a site plan' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send Request' }));
    await waitFor(() => expect(bodies()).toEqual([
      ['/api/permits/5/workflow/1', { status: 'revisions_required', applicant_message: 'Add a site plan' }],
    ]));
  });
});

it('shows an applicant what to change and sends the application back', async () => {
  const onUpdated = vi.fn();
  render(<ApplicantChangesPanel permit={{ id: 5, status: 'needs_info', review_notes: 'Add a site plan' }} onUpdated={onUpdated} onOpenDocuments={vi.fn()} />);
  expect(screen.getByText('Add a site plan')).toBeInTheDocument();
  expect(screen.getByText(/Before you send it back, change an answer, add a document, or send the city a message/)).toBeInTheDocument();
  mockApi.mockRejectedValueOnce(new Error('Nothing has changed since the city asked for changes.'));
  fireEvent.click(screen.getByRole('button', { name: 'Send Back to City' }));
  expect(await screen.findByText('Nothing has changed since the city asked for changes.')).toBeInTheDocument();
  expect(onUpdated).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'Send Back to City' }));
  await waitFor(() => expect(onUpdated).toHaveBeenCalled());
  expect(mockApi).toHaveBeenCalledWith('/api/permits/5/resubmit', { method: 'POST' });
});

describe('what is left', () => {
  it('lists everything at once, each with the way to it, and no longer urges to go on', async () => {
    answer = { target: 'approved', left: [{ text: 'Required documents are missing: Plans.', tab: 'documents' }, { text: 'Review is not finished: Fire.', tab: 'workflow' }] };
    const onOpenTab = vi.fn();
    show({ status: 'under_review' }, { onOpenTab });
    expect(await screen.findByText('Before it can be approved:')).toBeInTheDocument();
    expect(screen.getAllByRole('listitem')).toHaveLength(2);
    fireEvent.click(screen.getByRole('button', { name: 'Go to Documents: Required documents are missing: Plans.' }));
    fireEvent.click(screen.getByRole('button', { name: /^Go to Workflow & Messages/ }));
    expect(onOpenTab.mock.calls).toEqual([['documents'], ['workflow']]);
    expect(screen.getByRole('button', { name: 'Approve Application' })).not.toHaveClass('primary');
  });

  it('is asked again after the permit changes', async () => {
    const { rerender } = show({ status: 'submitted' });
    await waitFor(() => expect(mockApi).toHaveBeenCalledTimes(1));
    rerender(<PermitNextStep permit={{ id: 5, status: 'approved', workflow_steps: [] }} onUpdated={vi.fn()} onOpenFees={vi.fn()} onOpenTab={vi.fn()} />);
    await waitFor(() => expect(mockApi).toHaveBeenCalledTimes(2));
  });

  it('says when it could not be checked, and does not say that the permit is ready', async () => {
    mockApi.mockRejectedValueOnce(new Error('Down'));
    show({ status: 'approved' });
    expect(await screen.findByText(/Could not check what is left/)).toBeInTheDocument();
    expect(panel()).not.toHaveTextContent('Ready to issue');
    fireEvent.click(screen.getByRole('button', { name: /Try Again|Retry/i }));
    await waitFor(() => expect(panel()).toHaveTextContent('Ready to issue'));
  });
});

describe('denying', () => {
  it('asks for the reason and sends it to the applicant', async () => {
    show({ status: 'under_review' });
    fireEvent.click(screen.getByRole('button', { name: 'Deny Application' }));
    fireEvent.change(screen.getByLabelText(/Why is the application denied/), { target: { value: ' Too close to the lake ' } });
    fireEvent.click(screen.getAllByRole('button', { name: 'Deny Application' })[1]);
    await waitFor(() => expect(bodies()).toEqual([['/api/permits/5', { status: 'denied', review_notes: 'Too close to the lake' }]]));
  });

  it('sends nothing without a reason', () => {
    show({ status: 'under_review' });
    fireEvent.click(screen.getByRole('button', { name: 'Deny Application' }));
    fireEvent.change(screen.getByLabelText(/Why is the application denied/), { target: { value: '   ' } });
    fireEvent.submit(screen.getByLabelText(/Why is the application denied/).closest('form'));
    expect(bodies()).toEqual([]);
  });
});

it('offers the step of the person who looks before that of somebody else', () => {
  const steps = [{ ...step(1, 'in_progress'), assigned_to: 'sam' }, { ...step(2, 'in_progress'), assigned_to: 'pat' }];
  expect(nextStep({ status: 'under_review', workflow_steps: steps }, 'pat').step.id).toBe(2);
  expect(nextStep({ status: 'under_review', workflow_steps: steps }, 'lee').step.id).toBe(1);
  expect(nextStep({ status: 'under_review', workflow_steps: [{ ...step(1, 'in_progress'), assigned_to: '' }, step(2, 'pending')] }).step.id).toBe(1);
});

describe('after the permit is issued', () => {
  const issued = (over, on = true) => nextStep({ status: 'issued', inspections: [], ...over }, '', on);
  const visit = (state, scheduled_date) => ({ state, scheduled_date, result: state });

  it.each([
    ['a visit to confirm', { inspections: [visit('requested', '2099-01-01'), visit('scheduled', '2020-01-01')] }, { kind: 'visits', visits: 1 }],
    ['a visit without a result', { inspections: [visit('scheduled', '2020-01-01'), visit('scheduled', '2099-01-01'), visit('passed', '2020-01-01')] }, { kind: 'results', visits: 1 }],
    ['a drawing to decide on', { as_built_status: 'under_review', inspections: [visit('scheduled', '2099-01-01')] }, { kind: 'as_built' }],
    ['closing', { inspections: [visit('scheduled', '2099-01-01')] }, { kind: 'close' }],
    ['closing, when no visit was made', {}, { kind: 'close' }],
    ['closing, while a visit is unfinished', { certificate_of_occupancy: 'passed', closing_inspection_issues: ['No final inspection is recorded.'] }, { kind: 'close' }],
  ])('goes on with %s', (_, over, next) => expect(issued(over)).toEqual(next));

  it('leaves closing to the notice that every inspection has passed', () => {
    expect(issued({ certificate_of_occupancy: 'passed', closing_inspection_issues: [] })).toBeNull();
    expect(issued({ certificate_of_occupancy: 'passed', closing_inspection_issues: [] }, false)).toEqual({ kind: 'close' });
  });

  it('does not look at visits while the city has inspections turned off', () => {
    expect(issued({ inspections: [visit('requested', '')] }, false)).toEqual({ kind: 'close' });
  });

  it('has nothing for a license, which runs out by itself', () => expect(issued({ permit_kind: 'annual_license' })).toBeNull());

  it('opens the inspections, and closes the permit', async () => {
    const onOpenTab = vi.fn();
    const { unmount } = show({ status: 'issued', inspections: [visit('requested', '')] }, { onOpenTab });
    expect(panel()).toHaveTextContent('The applicant asked for 1 inspection. Confirm the day.');
    fireEvent.click(screen.getByRole('button', { name: 'Go to Inspections' }));
    expect(onOpenTab).toHaveBeenCalledWith('inspections');
    unmount();
    show({ status: 'issued', inspections: [] });
    expect(panel()).toHaveTextContent('No inspection is recorded.');
    fireEvent.click(screen.getByRole('button', { name: 'Close Permit' }));
    await waitFor(() => expect(bodies()).toEqual([['/api/permits/5', { status: 'closed' }]]));
  });
});

describe('the deadline to decide', () => {
  const clock = { started: true, applies: true, counted_from: 'submitted', start_date: '2026-03-01', statutory_days: 60, deadline_date: '2026-04-30', days_remaining: 5, urgency: 'warning' };

  it('is at the top, and takes the day the application was complete', async () => {
    const onUpdated = vi.fn();
    const onOpenTab = vi.fn();
    show({ status: 'under_review', statutory_clock: clock }, { onUpdated, onOpenTab });
    expect(panel()).toHaveTextContent('Decide by 30 Apr 2026 5 days left 60 days from 1 Mar 2026.');
    fireEvent.change(screen.getByLabelText(/Day the application was complete/), { target: { value: '2026-03-04' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Complete Date' }));
    await waitFor(() => expect(bodies()).toEqual([['/api/permits/5', { planning_data: { complete_date: '2026-03-04' } }]]));
    await waitFor(() => expect(onUpdated).toHaveBeenCalled());
    fireEvent.click(screen.getByRole('button', { name: 'Change Deadline' }));
    expect(onOpenTab).toHaveBeenCalledWith('planning');
  });

  it('shows at the field why a day is refused', async () => {
    const refused = Object.assign(new Error('The application is complete only once that day has come.'), {
      detail: [{ loc: ['body', 'complete_date'], msg: 'The application is complete only once that day has come.' }],
    });
    mockApi.mockImplementation((path, opts) => (opts?.method ? Promise.reject(refused) : Promise.resolve(answer)));
    show({ status: 'under_review', statutory_clock: clock });
    fireEvent.change(screen.getByLabelText(/Day the application was complete/), { target: { value: '2099-03-04' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Complete Date' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('only once that day has come');
    expect(screen.getByLabelText(/Day the application was complete/)).toBeInvalid();
  });

  it.each([
    ['once complete', { status: 'under_review', statutory_clock: { ...clock, counted_from: 'complete', extended: true } }, true],
    ['once decided', { status: 'approved', statutory_clock: clock }, false],
    ['without a deadline', { status: 'under_review', statutory_clock: { started: false, applies: false } }, false],
  ])('asks for no day %s', (_, permit, shown) => {
    show(permit);
    expect(screen.queryByLabelText(/Day the application was complete/)).toBeNull();
    expect(panel().textContent.includes('Decide by')).toBe(shown);
  });

  it.each([[-1, 'Overdue by 1 day'], [0, 'Due today'], [1, '1 day left'], [20, '20 days left']])('words %i days', (days, words) => {
    expect(timeLeft(days)).toBe(words);
  });
});
