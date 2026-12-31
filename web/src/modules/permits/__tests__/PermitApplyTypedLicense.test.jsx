import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import PermitApplyPage from '../PermitApplyPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));

describe('PermitApplyPage typed contractor license', () => {
  it('warns when a license typed by hand is not compliant', async () => {
    mockApi.mockImplementation(async (path) => {
      if (path === '/api/permits/catalog') {
        return { types: [{ id: 1, name: 'Plumbing Permit', kind: 'construction' }], uses: [{ id: 11, permit_type_id: 1, name: 'Tub' }], settings: {} };
      }
      if (path === '/api/permits/contractors/check?license=MN-PL-1') {
        return { matched: true, compliant: false, issues: ['License expired on 2026-10-26'] };
      }
      return [];
    });
    render(<PermitApplyPage />, { at: '/app/permits-apply?type=1&use=11' });

    const license = await screen.findByLabelText(/Contractor State License/);
    fireEvent.change(license, { target: { value: 'MN-PL-1' } });
    fireEvent.blur(license);

    expect(await screen.findByText(/License expired on 2026-10-26/)).toBeInTheDocument();
  });
});
