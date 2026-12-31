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
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import MyAccountPage from '../MyAccountPage.jsx';
import { refresh } from '../loaded.js';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../modules/permits/ContractorProfileCard.jsx', () => ({
  default: ({ userEmail }) => <div data-testid="contractor-profile-card">{userEmail}</div>,
}));

describe('payment links and contractor view', () => {
  beforeEach(() => {
    mockApi.mockReset();
    window.history.replaceState(null, '', '/app/my-account');
  });

  const sampleAccount = {
    user: { id: 10, username: 'resident1', role: 'applicant', email: 'res@example.com' },
    enabled_modules: ['permits', 'complaints', 'calendar', 'reservations', 'records', 'communications'],
    stripe_enabled: false,
    external_payment_url: 'https://secure.cpteller.com/terminal/portal/?op=DEMO_PORTAL_OP',
    counts: { open_permits: 1, total_permits: 1, upcoming_inspections: 0, open_complaints: 1, total_complaints: 1 },
    permits: [
      { id: 42, permit_number: 'PRM-2026-0042', permit_type_name: 'Fence', property_address: '10 Oak St', payment_status: 'unpaid', fee_amount: '$120.00', fee_summary: { balance_due_cents: 12000 } },
    ],
    reservations: [
      { id: 5, reservation_number: 'RES-2026-0005', facility_name: 'Pavilion', event_date: '2026-08-01', status: 'confirmed', payment_status: 'unpaid', fee_text: '$50.00 + $100.00 deposit', total_cents: 15000 },
    ],
    bills: [
      { id: 9, bill_type: 'citation', reference_number: 'CIT-2026-0009', description: 'Parking', payment_status: 'partial', amount_due: '$59.90', balance_due: '$19.80', amount_paid: '$40.10', service_address: '10 Oak St' },
    ],
    complaints: [{ id: 1, complaint_number: 'CMP-1' }],
    inspections: [],
    records_requests: [],
    form_submissions: [],
    subscriptions: [],
  };

  const me = { ...sampleAccount.user, permissions: ['permits.submit'] };

  it('offers two-factor sign-in to staff, and to whoever still has it on', async () => {
    mockApi.mockImplementation(async (path, opts) => (opts?.method ? {} : sampleAccount));
    const heading = () => screen.queryByRole('heading', { name: 'Two-Factor Sign-In for Your Account' });
    window.history.replaceState(null, '', '/app/my-account');
    const { rerender } = render(<MyAccountPage me={me} onNavigate={vi.fn()} />);
    expect(await screen.findByText('Open Permits')).toBeInTheDocument();
    expect(heading()).not.toBeInTheDocument();
    rerender(<MyAccountPage me={{ ...me, does_staff_work: true, is_platform_support: true }} onNavigate={vi.fn()} />);
    expect(heading()).not.toBeInTheDocument();
    rerender(<MyAccountPage me={{ ...me, does_staff_work: true }} onNavigate={vi.fn()} />);
    expect(heading()).toBeInTheDocument();
    rerender(<MyAccountPage me={{ ...me, totp_enabled: true }} onNavigate={vi.fn()} />);
    fireEvent.change(screen.getByLabelText(/^Password/), { target: { value: 'pw' } });
    fireEvent.change(screen.getByLabelText(/^6-digit code/), { target: { value: '123456' } });
    fireEvent.click(screen.getByRole('button', { name: 'Turn Off Two-Factor Sign-In' }));
    await waitFor(() => expect(heading()).not.toBeInTheDocument());
  });

  it('shows permits only to those who may apply for them', async () => {
    mockApi.mockResolvedValue(sampleAccount);
    const { unmount } = render(<MyAccountPage me={me} onNavigate={vi.fn()} />);
    expect(await screen.findByText('Open Permits')).toBeInTheDocument();
    unmount();
    render(<MyAccountPage me={{ ...me, permissions: [] }} onNavigate={vi.fn()} />);
    expect(await screen.findByText(/Unpaid Fees \(2\)/)).toBeInTheDocument();
    expect(screen.queryByText('Open Permits')).toBeNull();
    expect(screen.queryByText('Upcoming Inspections')).toBeNull();
    expect(screen.queryByRole('button', { name: /My Permits/ })).toBeNull();
  });

  it('says which parts could not be loaded, and tries again', async () => {
    mockApi.mockResolvedValueOnce({ ...sampleAccount, permits: [], unavailable: ['Permits & Inspections'] });
    mockApi.mockResolvedValue({ ...sampleAccount, unavailable: [] });
    render(<MyAccountPage me={me} onNavigate={vi.fn()} />);

    expect(await screen.findByRole('alert')).toHaveTextContent(/may be incomplete: Permits & Inspections/);
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument());
  });

  it('renders clickable View/Resolve and pre-filled CPTeller Pay Online links for all unpaid items', async () => {
    mockApi.mockResolvedValue(sampleAccount);
    const onNavigate = vi.fn();

    render(<MyAccountPage me={me} onNavigate={onNavigate} />);

    expect(await screen.findByText(/Action Required: Unpaid Fees \(3\)/i)).toBeInTheDocument();

    // Permit View button navigates to my-permits/42
    fireEvent.click(screen.getByRole('button', { name: 'View Permit PRM-2026-0042' }));
    expect(onNavigate).toHaveBeenCalledWith('my-permits/42');

    // Quick-links card navigates instead of rendering duplicate Permits/Complaints tables
    expect(screen.getByRole('button', { name: 'My Permits (1) →' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'My Reports (1) →' })).toBeInTheDocument();

    // Pre-filled CPTeller Pay Online links exist when Stripe is disabled
    const payLinks = screen.getAllByRole('link', { name: /^Pay Online/i });
    expect(payLinks.length).toBe(3);
    expect(payLinks[0].getAttribute('href')).toContain('Comments=PRM-2026-0042&Amount=120.00');
    expect(payLinks[1].getAttribute('href')).toContain('Comments=RES-2026-0005&Amount=150.00');
    expect(payLinks[2].getAttribute('href')).toContain('Comments=CIT-2026-0009&Amount=19.80');
  });

  it('renders standalone Contractor Registration view at its own address', async () => {
    mockApi.mockResolvedValue(sampleAccount);
    window.history.replaceState(null, '', '/app/my-account/contractor');
    const { rerender } = render(<MyAccountPage me={me} onNavigate={vi.fn()} />);

    expect(await screen.findByText('Contractor Registration')).toBeInTheDocument();
    // Only a confirmed address may be a contractor's, so another one is not filled in.
    expect(screen.getByTestId('contractor-profile-card')).not.toHaveTextContent('res@example.com');
    mockApi.mockResolvedValue({ ...sampleAccount, user: { ...sampleAccount.user, email_verified: true } });
    rerender(<MyAccountPage key="again" me={me} onNavigate={vi.fn()} />);
    await waitFor(() => expect(screen.getByTestId('contractor-profile-card')).toHaveTextContent('res@example.com'));
  });
});

describe('fees, profile and forms', () => {
  const BILL = {
    id: 1, bill_type: 'utility', reference_number: 'UTIL-1', amount_due: '$1,100.00', balance_due: '$1,060.00', amount_paid: '$40.00',
    payment_status: 'partial', due_date: '2026-12-01',
  };
  const calls = (path) => mockApi.mock.calls.filter(([p]) => p === path).map(([, o]) => JSON.parse(o.body));

  beforeEach(() => {
    mockApi.mockReset();
    window.history.replaceState(null, '', '/app/license-fees');
  });

  const account = {
    user: { id: 1, username: 'pat', role: 'applicant', email: 'pat@example.com', first_name: 'Pat', last_name: 'Lee' },
    enabled_modules: ['permits', 'calendar', 'reservations', 'communications'],
    counts: {},
    permits: [{ id: 1, permit_number: 'P-1', status: 'revoked', payment_status: 'unpaid', fee_amount: '$10' }],
    reservations: [
      { id: 1, reservation_number: 'R-1', status: 'pending', payment_status: 'unpaid', fee_text: '$20.00', total_cents: 2000, event_date: '2026-12-24' },
      { id: 2, reservation_number: 'R-2', status: 'approved', payment_status: 'waived', fee_text: '$20.00', total_cents: 2000, event_date: '2026-12-24' },
    ],
    bills: [BILL, { ...BILL, id: 2, reference_number: 'UTIL-2', payment_status: 'waived', balance_due: '$0.00' }],
    form_submissions: [{ id: 1, form_title: 'Block Party Form', form_kind: 'form', status: 'new', created_at: '2026-12-01T12:00:00Z' }],
  };

  it('lists only what can be paid, at the amount still owed, and shows submitted forms', async () => {
    mockApi.mockResolvedValue(account);
    render(<MyAccountPage onNavigate={vi.fn()} />);
    expect(await screen.findByText('Action Required: Unpaid Fees (1)')).toBeInTheDocument();
    expect(screen.getByText('$1,060.00')).toBeInTheDocument();
    expect(screen.getByText('Block Party Form')).toBeInTheDocument();
  });

  it.each([
    ['pat', 'You sign in with your username, pat, or with this address.'],
    ['old@example.com', 'You sign in with this address.'],
  ])('says before a change which address signs in after it (%s)', async (username, said) => {
    mockApi.mockResolvedValue({ ...account, user: { ...account.user, username } });
    render(<MyAccountPage onNavigate={vi.fn()} />);
    const box = await screen.findByLabelText('Email address');
    expect(box).toHaveAccessibleDescription(`${said} After you change it, only the new address signs in, not the old one.`);
    expect(screen.getByText('Signed in as', { exact: false })).not.toHaveTextContent('old@example.com');
  });

  it('sends only the profile fields that changed', async () => {
    mockApi.mockImplementation(async (path, opts) => (opts?.method ? {} : account));
    render(<MyAccountPage onNavigate={vi.fn()} />);
    fireEvent.change(await screen.findByLabelText('Last Name'), { target: { value: 'Li' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Profile' }));
    await waitFor(() => expect(calls('/api/my-account/profile')).toEqual([{ last_name: 'Li' }]));
  });

  it('refreshes after a payment is confirmed', async () => {
    mockApi.mockResolvedValue(account);
    render(<MyAccountPage onNavigate={vi.fn()} />);
    await screen.findByText('Action Required: Unpaid Fees (1)');
    mockApi.mockResolvedValue({ ...account, bills: [] });
    await act(() => refresh()); // as useSession.ts does
    await waitFor(() => expect(screen.queryByText(/Action Required/)).toBeNull());
  });

  it('shows a load failure with a retry', async () => {
    mockApi.mockRejectedValueOnce(new Error('Server unavailable')).mockResolvedValue(account);
    render(<MyAccountPage onNavigate={vi.fn()} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Server unavailable');
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('Action Required: Unpaid Fees (1)')).toBeInTheDocument();
  });
});
