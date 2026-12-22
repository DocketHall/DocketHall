/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import PropertyProfilePage from '../PropertyProfilePage.jsx';

const mockApi = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
  formatDate: (d) => d || '—',
}));

vi.mock('../../../core/toast.jsx', () => ({
  useToast: () => vi.fn(),
}));

describe('PropertyProfilePage address autocomplete', () => {
  const sampleParcels = [
    { id: 1, parcel_id: '12-030-21-01', address: '312 Cedar Lane', owner_name: 'Jane Doe' },
    { id: 2, parcel_id: '12-030-21-02', address: '315 Cedar Lane', owner_name: 'John Smith' },
    { id: 3, parcel_id: '12-030-22-09', address: '900 Oak Avenue', owner_name: 'Acme LLC' },
  ];

  beforeEach(() => {
    mockApi.mockReset();
    mockApi.mockImplementation(async (url) => {
      if (url === '/api/permits/parcels' || url === '/api/permits/parcels/map') {
        return sampleParcels;
      }
      if (url === '/api/branding') {
        return { city_title: 'Oakridge Village' };
      }
      if (url.startsWith('/api/permits/parcels/profile')) {
        return {
          parcel: sampleParcels[0],
          permits: [],
          inspections: [],
          code_enforcement: [],
          compliance_programs: [],
        };
      }
      return {};
    });
  });

  it('shows matching properties in a dropdown while typing an address and loads profile on select', async () => {
    render(<PropertyProfilePage onNavigate={vi.fn()} />);

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/permits/parcels/map');
    });

    const addrInput = screen.getByLabelText('Street Address');
    fireEvent.change(addrInput, { target: { value: 'Cedar' } });

    const listbox = await screen.findByRole('listbox', { name: 'Matching properties' });
    expect(listbox).toHaveTextContent('312 Cedar Lane');
    expect(listbox).toHaveTextContent('315 Cedar Lane');
    expect(listbox).not.toHaveTextContent('900 Oak Avenue');

    fireEvent.click(screen.getByRole('option', { name: /312 Cedar Lane/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/permits/parcels/profile?parcel_id=12-030-21-01&address=312+Cedar+Lane',
      );
    });
    expect(screen.getByLabelText('Parcel ID')).toHaveValue('12-030-21-01');
  });
});
