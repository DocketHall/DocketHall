import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import PermitApplyPage from '../PermitApplyPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));

describe('PermitApplyPage field labels', () => {
  it('says "required" only for fields the permit type requires', async () => {
    mockApi.mockImplementation(async (path) => {
      if (path === '/api/permits/catalog') {
        return {
          types: [{ id: 1, name: 'Building Permit', kind: 'construction', required_fields: ['property_address'] }],
          uses: [{ id: 11, permit_type_id: 1, name: 'Deck' }],
          settings: {},
        };
      }
      return [];
    });
    render(<PermitApplyPage />, { at: '/app/permits-apply?type=1&use=11' });

    expect(await screen.findByLabelText('Land Address (required)')).toBeRequired();
    for (const name of ['Building Name', 'Suite / Unit ID', 'Parcel Number', 'Owner Name', 'Estimated Project Value']) {
      expect(screen.getByLabelText(name)).not.toBeRequired();
    }
  });
});
