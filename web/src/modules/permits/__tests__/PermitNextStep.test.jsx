import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import ApplicantChangesPanel from '../ApplicantChangesPanel.jsx';
import PermitNextStep, { nextStep } from '../PermitNextStep.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (...args) => mockApi(...args) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));

const step = (id, status) => ({ id, status, step_name: `Step ${id}`, department: '', assigned_to: 'pat' });
const bodies = () => mockApi.mock.calls.map(([path, opts]) => [path, opts.body ? JSON.parse(opts.body) : null]);

beforeEach(() => {
  mockApi.mockReset();
  mockApi.mockResolvedValue({});
});

describe('staff next step', () => {
  it('follows a permit from review to issuance', () => {
    const due = { balance_due_cents: 5000 };
    expect(nextStep({ status: 'submitted', workflow_steps: [step(1, 'in_progress'), step(2, 'pending')] })).toMatchObject({ kind: 'review', step: { id: 1 } });
    expect(nextStep({ status: 'under_review', workflow_steps: [step(1, 'approved'), step(2, 'in_progress')] })).toMatchObject({ kind: 'approve', step: { id: 2 } });
    expect(nextStep({ status: 'needs_info' }).kind).toBe('waiting');
    expect(nextStep({ status: 'approved', fee_summary: due }).kind).toBe('payment');
    expect(nextStep({ status: 'approved' }).kind).toBe('issue');
    expect(nextStep({ status: 'issued' })).toBeNull();
  });

  it('finishes the last step and approves the permit with one click', async () => {
    render(<PermitNextStep permit={{ id: 5, status: 'under_review', workflow_steps: [step(2, 'in_progress')], fee_summary: { balance_due_cents: 5000 } }} onUpdated={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: 'Approve and Request Payment' }));
    await waitFor(() => expect(bodies()).toEqual([
      // The permit's own email says it was approved, so the step does not send a second one.
      ['/api/permits/5/workflow/2', { status: 'approved', notify_staff: false }],
      ['/api/permits/5', { status: 'approved' }],
    ]));
  });

  it.each([
    ['under_review', [step(2, 'in_progress')], 'Approve Application'],
    ['approved', [], 'Issue Permit'],
  ])('offers neither approval nor issue of a %s permit while documents are missing', (status, steps, button) => {
    const at = { id: 5, status, workflow_steps: steps, missing_documents: ['Design Plans', 'Land Survey / Photos'] };
    const { rerender } = render(<PermitNextStep permit={at} onUpdated={vi.fn()} />);
    expect(screen.queryByRole('button', { name: button })).toBeNull();
    expect(screen.getByText(/Missing required documents: Design Plans, Land Survey \/ Photos\./)).toBeInTheDocument();
    rerender(<PermitNextStep permit={{ ...at, missing_documents: [] }} onUpdated={vi.fn()} />);
    expect(screen.getByRole('button', { name: button })).toBeInTheDocument();
    expect(screen.queryByText(/Missing required documents/)).toBeNull();
  });

  it('says when the listed fee has not been assessed', () => {
    render(<PermitNextStep permit={{ id: 5, status: 'approved', workflow_steps: [], unassessed_listed_fee: '$100.00' }} onUpdated={vi.fn()} />);
    expect(screen.getByText(/This item lists a fee of \$100\.00, and none has been assessed\./)).toBeInTheDocument();
    expect(screen.queryByText(/Ready to issue/)).toBeNull();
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
