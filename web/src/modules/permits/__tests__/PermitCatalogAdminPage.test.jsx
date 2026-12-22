import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import PermitCatalogAdminPage from '../PermitCatalogAdminPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const bodyOf = (call) => JSON.parse(call[1].body);
const callsTo = (path, method) => apiCalls(mockApi, method, path);
const serve = (routes) => serveApi(mockApi, routes);

beforeEach(() => {
  mockApi.mockReset();
  localStorage.clear();
  sessionStorage.clear();
  serve({});
});

describe('PermitCatalogAdminPage', () => {
  it('adds a question with Enter without closing the category editor', async () => {
    serve({ 'GET /api/permits/admin/catalog': { settings: {}, types: [{ id: 1, name: 'Building' }], uses: [] } });
    render(<PermitCatalogAdminPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Category & Form for Building' }));
    const label = screen.getByLabelText('Question / Field Label');
    expect(label.closest('form')).toBeNull();
    fireEvent.change(label, { target: { value: 'Lot size' } });
    fireEvent.keyDown(label, { key: 'Enter' });
    await waitFor(() => expect(callsTo('/api/permits/admin/types/1', 'PATCH')).toHaveLength(1));
    expect(bodyOf(callsTo('/api/permits/admin/types/1', 'PATCH')[0]).custom_fields[0].label).toBe('Lot size');
    expect(screen.getByLabelText('Category Name (required)')).toBeInTheDocument();
  });
});
