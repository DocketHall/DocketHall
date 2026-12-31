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

import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import CitationsContestsTab from '../CitationsContestsTab.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

describe('contested citations', () => {
  const serveCitation = (citation) => mockApi.mockImplementation(async (path, opts) => (opts?.method ? citation : [citation]));
  const CITATION = { id: 1, reference_number: 'CIT-1', payer_name: 'Pat', amount_due: '$1,050.00', balance_due: '$1,050.00', dispute_status: 'contested', dispute_notes: '' };

  beforeEach(() => {
    mockApi.mockReset();
    serveCitation(CITATION);
  });

  it('shows the fine and sends an adjusted amount only when it changed', async () => {
    render(<CitationsContestsTab />);
    expect(await screen.findByText('$1,050.00')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Review/ }));
    expect(screen.getByLabelText(/Adjusted Fine Amount/)).toHaveValue('1050.00');
    fireEvent.click(screen.getByRole('button', { name: 'Uphold Citation' }));
    await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/payments/bills/1', {
      method: 'PATCH', body: JSON.stringify({ dispute_status: 'upheld', dispute_notes: '' }), opened: { dispute_notes: expect.any(String), amount_due: expect.any(String) },
    }));
  });

  it.each([['$40.00', true], ['$0.00', false]])('says that a decision does not give back what was paid: %s', async (amount_paid, says) => {
    mockApi.mockResolvedValue([{ ...CITATION, amount_paid }]);
    render(<CitationsContestsTab />);
    fireEvent.click(await screen.findByRole('button', { name: /Review/ }));
    expect(Boolean(screen.queryByText(/\$40\.00\. No decision gives this back by itself/))).toBe(says);
  });

  it('opens the contest that an email links to', async () => {
    window.history.replaceState(null, '', '/app/citations-manage/contests?edit=contest-1');
    render(<CitationsContestsTab />);
    expect(await screen.findByRole('button', { name: 'Uphold Citation' })).toBeInTheDocument();
    window.history.replaceState(null, '', '/');
  });

  it('does not record the resident\u2019s reason as the city\u2019s decision', async () => {
    serveCitation({ ...CITATION, dispute_notes: 'Meter was broken' });
    render(<CitationsContestsTab />);
    fireEvent.click(await screen.findByRole('button', { name: /Review/ }));
    expect(screen.getByLabelText(/Hearing Decision/)).toHaveValue('');
    fireEvent.click(screen.getByRole('button', { name: 'Uphold Citation' }));
    await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/payments/bills/1', {
      method: 'PATCH', body: JSON.stringify({ dispute_status: 'upheld' }), opened: { dispute_notes: expect.any(String), amount_due: expect.any(String) },
    }));
  });

  it('keeps the resident\u2019s reason when a decision is written', async () => {
    serveCitation({ ...CITATION, dispute_notes: 'Meter was broken' });
    render(<CitationsContestsTab />);
    fireEvent.click(await screen.findByRole('button', { name: /Review/ }));
    fireEvent.change(screen.getByLabelText(/Hearing Decision/), { target: { value: 'Upheld' } });
    fireEvent.click(screen.getByRole('button', { name: 'Uphold Citation' }));
    await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/payments/bills/1', {
      method: 'PATCH', body: JSON.stringify({ dispute_status: 'upheld', dispute_notes: 'Resident: Meter was broken\nDecision: Upheld' }), opened: { dispute_notes: expect.any(String), amount_due: expect.any(String) },
    }));
  });

  it('shows how to reach the person who contested', async () => {
    mockApi.mockResolvedValue([{ ...CITATION, dispute_contact_email: 'pat@example.com', dispute_contact_phone: '651-555-0100' }]);
    render(<CitationsContestsTab />);
    fireEvent.click(await screen.findByRole('button', { name: /Review/ }));
    expect(screen.getByRole('link', { name: 'pat@example.com' })).toHaveAttribute('href', 'mailto:pat@example.com');
    expect(screen.getByText(/651-555-0100/)).toBeInTheDocument();
  });

  it('tells staff that the decision and notes are emailed', async () => {
    render(<><ConfirmDialogHost /><CitationsContestsTab /></>);
    fireEvent.click(await screen.findByRole('button', { name: /Review/ }));
    expect(screen.getByLabelText(/Hearing Decision/)).toHaveAccessibleDescription(/emailed the decision, a changed amount and these notes/);
  });

  it('asks the server for the chosen dispute status', async () => {
    render(<CitationsContestsTab />);
    await screen.findByText('CIT-1');
    fireEvent.change(screen.getByLabelText('Filter contested citations'), { target: { value: 'resolved' } });
    await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/payments/bills?bill_type=citation&dispute_status=resolved&limit=200&offset=0'));
  });

  it('shows a load failure with a retry', async () => {
    mockApi.mockRejectedValueOnce(new Error('Server unavailable'));
    render(<CitationsContestsTab />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Server unavailable');
    expect(screen.queryByText('No citations match this filter.')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('CIT-1')).toBeInTheDocument();
  });
});

describe('hearing outcomes', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('loads contested citations and resolves hearing outcome (uphold & dismiss)', async () => {
    const bills = [
      {
        id: 11,
        reference_number: 'CIT-2026-0011',
        payer_name: 'Jordan Driver',
        payer_email: 'jordan@example.com',
        description: 'Overnight Parking',
        amount_due: '50.00', balance_due: '$50.00',
        dispute_status: 'contested',
        dispute_notes: 'Pass fell off mirror.',
      },
    ];

    mockApi.mockImplementation(async (url, opts) => {
      if (url === '/api/payments/bills?bill_type=citation&dispute_status=contested&limit=200&offset=0') return bills;
      if (url === '/api/payments/bills/11' && opts?.method === 'PATCH') return {};
      return {};
    });

    render(<><ConfirmDialogHost /><CitationsContestsTab /></>);

    expect(await screen.findByText('CIT-2026-0011')).toBeInTheDocument();
    expect(screen.getByText('Pass fell off mirror.')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Review \/ Resolve/i }));
    expect(screen.getByText(/Hearing Review: CIT-2026-0011/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Adjusted Fine Amount/), { target: { value: '25.00' } });
    fireEvent.change(screen.getByLabelText(/Hearing Decision & Notes/), { target: { value: 'Reduced to $25' } });
    fireEvent.click(screen.getByRole('button', { name: 'Uphold Citation' }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/payments/bills/11',
        expect.objectContaining({
          method: 'PATCH',
          body: JSON.stringify({
            dispute_status: 'upheld',
            dispute_notes: 'Resident: Pass fell off mirror.\nDecision: Reduced to $25',
            amount_due: '25.00',
          }),
        }),
      );
    });

    // Also test Dismiss & Waive outcome, once the first decision is saved and its form is closed
    await waitFor(() => expect(screen.queryByText(/Hearing Review:/)).toBeNull());
    fireEvent.click(screen.getByRole('button', { name: /Review \/ Resolve/i }));
    fireEvent.click(screen.getByRole('button', { name: /Dismiss & Waive Citation/i }));
    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/payments/bills/11',
        expect.objectContaining({
          method: 'PATCH',
          body: JSON.stringify({
            dispute_status: 'dismissed',
            payment_status: 'waived',
          }),
        }),
      );
    });
  });
});

describe('a refused decision', () => {
  beforeEach(() => {
    localStorage.clear();
    mockApi.mockReset();
    // jsdom has no canvas.
    HTMLCanvasElement.prototype.getContext = () => new Proxy({}, { get: () => () => {}, set: () => true });
    HTMLCanvasElement.prototype.toDataURL = () => 'data:image/png;base64,AA==';
  });

  it('keeps a failed hearing decision on the form and marks the field', async () => {
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method === 'PATCH') {
        throw Object.assign(new Error('Fine must be positive'), {
          detail: [{ loc: ['body', 'amount_due'], msg: 'Fine must be positive' }],
        });
      }
      return [{ id: 1, reference_number: 'CIT-1', payer_name: 'Ann', amount_due: '50.00', balance_due: '$50.00', dispute_status: 'contested' }];
    });
    render(<CitationsContestsTab />);
    fireEvent.click(await screen.findByRole('button', { name: 'Review / Resolve citation CIT-1' }));
    const amount = screen.getByLabelText('Adjusted Fine Amount ($)');
    fireEvent.change(amount, { target: { value: '-5' } });
    fireEvent.change(screen.getByLabelText(/Hearing Decision/), { target: { value: 'Reduced' } });
    fireEvent.click(screen.getByRole('button', { name: 'Uphold Citation' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Fine must be positive');
    expect(amount).toHaveValue('-5');
    expect(screen.getByLabelText(/Hearing Decision/)).toHaveValue('Reduced');
    // The field is marked just after the message appears.
    await waitFor(() => expect(amount).toHaveAttribute('aria-invalid', 'true'));
    await waitFor(() => expect(amount).toHaveFocus());
  });

  it('keeps a long decision whole under a long reason, and stops at what fits', async () => {
    const bill = {
      id: 12, reference_number: 'CIT-2026-0012', payer_name: 'Sam Roe', description: 'Parking', amount_due: '$50.00', balance_due: '$50.00',
      amount_paid: '$0.00', dispute_status: 'contested', dispute_notes: 'r'.repeat(2000), payment_status: 'unpaid',
    };
    mockApi.mockImplementation(async (url, opts) => (opts?.method === 'PATCH' ? {} : url.startsWith('/api/payments/bills?') ? [bill] : {}));
    render(<CitationsContestsTab />);
    fireEvent.click(await screen.findByRole('button', { name: /Review \/ Resolve/i }));
    const box = screen.getByLabelText(/Hearing Decision & Notes/);
    const decision = 'd'.repeat(box.maxLength);
    expect(decision.length).toBeGreaterThan(2000);
    fireEvent.change(box, { target: { value: decision } });
    fireEvent.click(screen.getByRole('button', { name: 'Uphold Citation' }));
    await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/payments/bills/12', expect.objectContaining({ method: 'PATCH' })));
    const sent = JSON.parse(mockApi.mock.calls.find(([url]) => url === '/api/payments/bills/12')[1].body).dispute_notes;
    expect(sent).toBe(`Resident: ${bill.dispute_notes}\nDecision: ${decision}`);
    expect(sent).toHaveLength(5000);
  });
});
