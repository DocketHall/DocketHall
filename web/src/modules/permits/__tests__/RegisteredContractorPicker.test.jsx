import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import PermitApplyPage from '../PermitApplyPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));

async function pickContractor(contractor) {
  mockApi.mockImplementation(async (path) => {
    if (path === '/api/permits/catalog') {
      return { types: [{ id: 1, name: 'Plumbing Permit', kind: 'construction' }], uses: [{ id: 11, permit_type_id: 1, name: 'Tub' }], settings: {} };
    }
    if (path === '/api/permits/contractors/registered') return [{ id: 7, license_number: 'GC-7', business_name: 'North Builders' }];
    if (path === '/api/permits/contractors/check?contractor_id=7') return { matched: true, compliant: true, issues: [], contractor };
    return [];
  });
  render(<PermitApplyPage />, { at: '/app/permits-apply?type=1&use=11' });
  const select = await screen.findByLabelText(/^Select Registered Contractor/);
  await screen.findByRole('option', { name: /North Builders/ });
  fireEvent.change(select, { target: { value: '7' } });
  return (await screen.findByText(/Verified Active/)).textContent;
}

describe('what the contractor picker says about a certificate of insurance', () => {
  it('claims nothing when there is no certificate and no date was sent', async () => {
    expect(await pickContractor({ id: 7, coi_on_file: false })).toBe('Verified Active');
  });

  it('says the certificate is on file without inventing a date', async () => {
    expect(await pickContractor({ id: 7, coi_on_file: true })).toBe('Verified Active (COI on File)');
  });

  it('shows the expiry date to those who are sent it', async () => {
    expect(await pickContractor({ id: 7, coi_on_file: false, insurance_expires_at: '2027-03-05' }))
      .toBe('Verified Active (COI Exp: 5 Mar 2027)');
  });
});

it('shows a contractor whose insurance has expired, and does not let them be chosen', async () => {
  mockApi.mockImplementation(async (path) => {
    if (path === '/api/permits/catalog') {
      return { types: [{ id: 1, name: 'Plumbing Permit', kind: 'construction' }], uses: [{ id: 11, permit_type_id: 1, name: 'Tub' }], settings: {} };
    }
    if (path === '/api/permits/contractors/registered') {
      return [
        { id: 7, license_number: 'GC-7', business_name: 'North Builders', insurance_expired: true, coi_on_file: true },
        { id: 8, license_number: 'GC-8', business_name: 'South Builders', insurance_expired: false },
      ];
    }
    return [];
  });
  render(<PermitApplyPage />, { at: '/app/permits-apply?type=1&use=11' });
  expect((await screen.findByRole('option', { name: 'North Builders (GC-7) · Insurance expired' })).disabled).toBe(true);
  expect(screen.getByRole('option', { name: 'South Builders (GC-8)' }).disabled).toBe(false);
});
