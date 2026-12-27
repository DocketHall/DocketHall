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

  it('says whether the fee is paid in the words of the server', () => {
    const permit = { status: 'approved', payment_status: 'unpaid', payment_text: 'Partly paid', fee_amount: '$120.00', fee_summary: { balance_due_cents: 4000 } };
    render(<ApplicantStatus permit={permit} startPermitCheckout={vi.fn()} />);
    expect(screen.getByText('Fee:').parentElement).toHaveTextContent('$120.00 (Partly paid)');
  });
});
