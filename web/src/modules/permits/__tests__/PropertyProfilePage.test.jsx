/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import PropertyProfilePage, { pointBounds } from '../PropertyProfilePage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

describe('property page', () => {
  const bodyOf = (call) => JSON.parse(call[1].body);
  const callsTo = (path, method) => apiCalls(mockApi, method, path);
  const serve = (routes) => serveApi(mockApi, routes);

  beforeEach(() => {
    mockApi.mockReset();
    localStorage.clear();
    sessionStorage.clear();
    serve({});
  });

  const parcel = { id: 1, parcel_id: 'P-1', address: '1 Elm', owner_name: 'Old', zoning_district: 'R-1' };

  it('sends only the edited parcel field', async () => {
    serve({
      'GET /api/permits/parcels/profile?parcel_id=P-1': { parcel, permits: [], inspections: [], code_enforcement: [], compliance_programs: [] },
      'POST /api/permits/parcels': parcel,
    });
    render(<PropertyProfilePage initialParcel="P-1" onNavigate={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Property' }));
    fireEvent.change(screen.getByLabelText('Owner Name'), { target: { value: 'New' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Property' }));
    await waitFor(() => expect(callsTo('/api/permits/parcels', 'POST')).toHaveLength(1));
    expect(bodyOf(callsTo('/api/permits/parcels', 'POST')[0])).toEqual({ parcel_id: 'P-1', owner_name: 'New' });
  });

  it('measures a very large map layer', () => {
    const points = Array.from({ length: 300_000 }, (_, i) => [i, i + 1]);
    expect(pointBounds(points)).toEqual([0, 299_999, 1, 300_000]);
    expect(pointBounds([])).toEqual([0, 1, 0, 1]);
  });

  it('looks an address up once, after typing stops, and says where it is sent', async () => {
    const fetchMock = vi.fn(async () => ({ ok: true, json: async () => [] }));
    vi.stubGlobal('fetch', fetchMock);
    vi.useFakeTimers();
    try {
      render(<PropertyProfilePage onNavigate={vi.fn()} />);
      await act(async () => {});
      fireEvent.click(screen.getByRole('button', { name: /Interactive Parcel/ }));
      for (const value of ['1', '10', '10 Oak']) {
        fireEvent.change(screen.getByLabelText('Street Address'), { target: { value } });
        act(() => { vi.advanceTimersByTime(200); });
      }
      expect(fetchMock).not.toHaveBeenCalled();
      await act(async () => { vi.advanceTimersByTime(1000); });
      expect(fetchMock).toHaveBeenCalledTimes(1);
      expect(fetchMock.mock.calls[0][0]).toContain('q=10%20Oak');
      expect(screen.getByText(/looked up with OpenStreetMap/)).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
      vi.unstubAllGlobals();
    }
  });
});

describe('address autocomplete', () => {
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
