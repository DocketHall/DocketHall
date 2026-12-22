import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import MyAccountPage from '../MyAccountPage.jsx';

const mockApi = vi.fn();

vi.mock('../api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
  formatDate: (d) => d || '—',
  formatDateOnly: (d) => d || '',
  ROLE_LABELS: { applicant: 'Resident / Applicant', admin: 'Administrator' },
}));

vi.mock('../toast.jsx', () => ({
  useToast: () => vi.fn(),
}));

vi.mock('../../modules/permits/ContractorProfileCard.jsx', () => ({
  default: ({ userEmail }) => <div data-testid="contractor-profile-card">{userEmail}</div>,
}));

describe('MyAccountPage workflows', () => {
  beforeEach(() => {
    mockApi.mockReset();
    window.history.replaceState(null, '', '/app/my-account');
  });

  const sampleAccount = {
    user: { id: 10, username: 'resident1', role: 'applicant', email: 'res@example.com' },
    enabled_modules: ['permits', 'complaints', 'calendar', 'records', 'communications'],
    stripe_enabled: false,
    external_payment_url: 'https://secure.cpteller.com/terminal/portal/?op=DEMO_PORTAL_OP',
    counts: { unpaid_items: 2, open_permits: 1, total_permits: 1, upcoming_inspections: 0, open_complaints: 1, total_complaints: 1 },
    permits: [
      { id: 42, permit_number: 'PRM-2026-0042', permit_type_name: 'Fence', property_address: '10 Oak St', payment_status: 'unpaid', fee_amount: '$120.00' },
    ],
    reservations: [
      { id: 5, reservation_number: 'RES-2026-0005', facility_name: 'Pavilion', event_date: '2026-08-01', status: 'confirmed', payment_status: 'unpaid', fee_amount: '$50.00' },
    ],
    bills: [
      { id: 9, bill_type: 'citation', reference_number: 'CIT-2026-0009', description: 'Parking', payment_status: 'unpaid', amount_due: '$35.00', service_address: '10 Oak St' },
    ],
    complaints: [{ id: 1, complaint_number: 'CMP-1' }],
    inspections: [],
    records_requests: [],
    form_submissions: [],
    subscriptions: [],
  };

  it('renders clickable View/Resolve and pre-filled CPTeller Pay Online links for all unpaid items', async () => {
    mockApi.mockResolvedValue(sampleAccount);
    const onNavigate = vi.fn();

    render(<MyAccountPage me={sampleAccount.user} onNavigate={onNavigate} />);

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
    expect(payLinks[0].getAttribute('href')).toContain('Comments=PRM-2026-0042');
    expect(payLinks[2].getAttribute('href')).toContain('Comments=CIT-2026-0009');
  });

  it('renders standalone Contractor Registration view when initialTab=contractor', async () => {
    mockApi.mockResolvedValue(sampleAccount);
    render(<MyAccountPage me={sampleAccount.user} onNavigate={vi.fn()} initialTab="contractor" />);

    expect(await screen.findByText('Contractor Registration')).toBeInTheDocument();
    expect(screen.getByTestId('contractor-profile-card')).toHaveTextContent('res@example.com');
  });
});
