import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import ApplicantStatus from '../workspace/ApplicantStatus.jsx';
import { outstandingReviewTags } from '../tabs/PermitWorkflowTab.jsx';

describe('what is shown as waiting', () => {
  it.each([['under_review', 1], ['denied', 0], ['withdrawn', 0]])('counts the open reviews of a %s permit', (status, count) => {
    const steps = [{ id: 1, status: 'in_progress', department: 'Permits', assigned_to: '' }];
    expect(outstandingReviewTags({ status, workflow_steps: steps })).toHaveLength(count);
  });

  it.each([
    ['$0.00', 0, 'Nothing due'],
    ['$50.00', 5000, 'Unpaid'],
    ['$0.00', 5000, 'Unpaid'],
  ])('calls a fee of %s with %i cents owing %s', (fee_amount, balance_due_cents, word) => {
    const permit = { status: 'approved', payment_status: 'unpaid', fee_amount, fee_summary: { balance_due_cents } };
    render(<ApplicantStatus permit={permit} startPermitCheckout={vi.fn()} />);
    expect(screen.getByText('Fee:').parentElement).toHaveTextContent(`${fee_amount} (${word})`);
  });
});
