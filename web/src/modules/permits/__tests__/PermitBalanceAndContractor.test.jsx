import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import PermitDetailWorkspace from '../PermitDetailWorkspace.jsx';
import ContractorProfileCard from '../ContractorProfileCard.jsx';

const mockApi = vi.fn();
const mockToast = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
  formatDate: (d) => d || '—',
  hasPermission: () => true,
}));

vi.mock('../../../core/toast.jsx', () => ({
  useToast: () => mockToast,
}));

vi.mock('../../../core/TermTip.jsx', () => ({
  default: ({ term }) => <span>{term}</span>,
}));

describe('Permit Balance Due payment & Contractor self-service', () => {
  beforeEach(() => {
    mockApi.mockReset();
    mockToast.mockReset();
  });

  const basePermit = {
    id: 42,
    permit_number: 'PRM-2026-0042',
    permit_type_name: 'Fence Permit',
    status: 'issued',
    payment_status: 'unpaid',
    fee_amount: '$120.00',
    applicant_name: 'Jane Resident',
    applicant_email: 'jane@example.com',
    property_address: '10 Oak St',
    requires_as_built: true,
    as_built_status: 'under_review',
    fee_summary: {
      fees_assessed_cents: 12000,
      payments_cents: 0,
      waivers_cents: 0,
      balance_due_cents: 12000,
    },
    workflow_steps: [],
    messages: [],
    activity_log: [],
    documents: [],
    inspections: [],
    watchers: [],
  };

  it('makes Balance Due clickable for CPTeller in resident view and hides Approve As-Built', async () => {
    mockApi.mockImplementation(async (url) => {
      if (url === '/api/permits/public/catalog') {
        return { settings: { payment_url: 'https://secure.cpteller.com/terminal/portal/?op=DEMO_PORTAL_OP' } };
      }
      if (url === '/api/payments/config') {
        return { enabled: false, external_payment_url: 'https://secure.cpteller.com/terminal/portal/?op=DEMO_PORTAL_OP' };
      }
      return {};
    });

    render(<PermitDetailWorkspace permit={basePermit} isManager={false} onUpdated={vi.fn()} onBack={vi.fn()} />);

    const balanceLink = await screen.findByRole('link', { name: /Balance Due:.*\$120\.00/i });
    expect(balanceLink.getAttribute('href')).toContain('Account=%7EPRM-2026-0042');
    expect(balanceLink.getAttribute('href')).toContain('Comments=PRM-2026-0042');
    expect(balanceLink.getAttribute('href')).toContain('Amount=120.00');
    expect(screen.queryByRole('button', { name: 'Approve As-Built' })).toBeNull();
  });

  it('triggers Stripe Checkout from Balance Due when Stripe is enabled', async () => {
    mockApi.mockImplementation(async (url, opts) => {
      if (url === '/api/permits/public/catalog') return { settings: {} };
      if (url === '/api/payments/config') return { enabled: true };
      if (url === '/api/payments/checkout' && opts?.method === 'POST') return { checkout_url: '' };
      return {};
    });

    render(<PermitDetailWorkspace permit={basePermit} isManager={false} onUpdated={vi.fn()} onBack={vi.fn()} />);

    const payBtn = await screen.findByRole('button', { name: /Balance Due:.*Pay Now/i });
    fireEvent.click(payBtn);

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/payments/checkout',
        expect.objectContaining({
          method: 'POST',
          body: JSON.stringify({ item_type: 'permit', item_id: 42 }),
        }),
      );
    });
  });

  it('loads and saves contractor registration self-service profile', async () => {
    mockApi.mockImplementation(async (url, opts) => {
      if (url === '/api/permits/contractors/mine' && !opts) {
        return {
          contractor: {
            id: 7,
            license_number: 'GC-900',
            business_name: 'Oakridge Builders',
            license_type: 'General Contractor',
            contact_name: 'Sam Builder',
            email: 'sam@oakridge.example',
          },
        };
      }
      if (url === '/api/permits/contractors/mine' && opts?.method === 'PATCH') {
        return { contractor: JSON.parse(opts.body) };
      }
      return {};
    });

    render(<ContractorProfileCard userEmail="sam@oakridge.example" />);

    expect(await screen.findByDisplayValue('Oakridge Builders')).toBeInTheDocument();
    fireEvent.change(screen.getByDisplayValue('Oakridge Builders'), {
      target: { value: 'Oakridge Builders LLC' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save Registration Updates' }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/permits/contractors/mine',
        expect.objectContaining({ method: 'PATCH' }),
      );
    });
  });
});
