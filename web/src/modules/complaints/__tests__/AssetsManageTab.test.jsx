import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../../test/fetch.js';
import { findRowAction, rowAction } from '../../../test/rowMenu.js';
import AssetsManageTab from '../AssetsManageTab.jsx';

describe('AssetsManageTab', () => {
  let fetchSpy;

  beforeEach(() => { window.confirm = vi.fn(() => true); });

  afterEach(() => vi.restoreAllMocks());

  it('offers no work order for a retired asset', async () => {
    const asset = (id, status) => ({ id, asset_tag: `AST-${id}`, name: `Hydrant ${id}`, category: 'Hydrant', status });
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => jsonResponse(String(url).startsWith('/api/complaints/assets?')
      ? { summary: { total: 2, operational: 1, needs_attention: 0, pm_due: 0 }, items: [asset(1, 'operational'), asset(2, 'retired')] } : {}));
    render(<AssetsManageTab canDelete />);
    expect(await screen.findByRole('button', { name: '+ Work Order: AST-1' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Edit asset AST-2' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: '+ Work Order: AST-2' })).not.toBeInTheDocument();
  });

  it('AssetsManageTab sends valid JSON when creating an asset', async () => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
      if (String(url).startsWith('/api/complaints/assets?') && (!opts || !opts.method || opts.method === 'GET')) {
        return jsonResponse({ summary: { total: 0, operational: 0, needs_attention: 0, pm_due: 0 }, items: [] });
      }
      if (url === '/api/complaints/assets' && opts?.method === 'POST') {
        return jsonResponse({ id: 1, asset_tag: 'AST-0001', name: 'Culvert #4' }, 201);
      }
      return jsonResponse({});
    });

    render(<AssetsManageTab canDelete />);
    fireEvent.click(screen.getByRole('button', { name: '+ Add Asset' }));
    fireEvent.change(screen.getByPlaceholderText('e.g. Oak & Main Fire Hydrant'), { target: { value: 'Culvert #4' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add Asset' }));

    await waitFor(() => {
      const postCall = fetchSpy.mock.calls.find(([u, o]) => u === '/api/complaints/assets' && o?.method === 'POST');
      expect(postCall).toBeTruthy();
      expect(typeof postCall[1].body).toBe('string');
      expect(JSON.parse(postCall[1].body)).toMatchObject({ name: 'Culvert #4' });
    });
  });

  it('changes only what was edited, keeps it when refused, and can be cancelled', async () => {
    const asset = { id: 1, asset_tag: 'AST-1', name: 'Hydrant', category: 'Hydrant', status: 'operational', condition: 'good', maintenance_interval_days: 90 };
    let refusal = jsonResponse({ detail: 'Try later' }, 500);
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
      if (opts?.method === 'PATCH') return refusal;
      return jsonResponse(String(url).startsWith('/api/complaints/assets?')
        ? { summary: { total: 1, operational: 1, needs_attention: 0, pm_due: 0 }, items: [asset] } : {});
    });
    render(<AssetsManageTab canDelete />);
    fireEvent.click(await findRowAction('Edit asset AST-1'));
    const days = screen.getByLabelText('PM Interval (Days, 0 = none)');
    expect(days).toHaveValue(90);
    fireEvent.change(days, { target: { value: '30' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Asset' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(days).toHaveValue(30);
    const [, sent] = fetchSpy.mock.calls.find(([, o]) => o?.method === 'PATCH');
    expect(JSON.parse(sent.body)).toEqual({ maintenance_interval_days: 30 });
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(screen.getByLabelText('PM Interval (Days, 0 = none)')).toHaveValue(0);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    refusal = jsonResponse({ ...asset, name: 'Hydrant B' });
    fireEvent.click(rowAction('Edit asset AST-1'));
    fireEvent.change(screen.getByPlaceholderText('e.g. Oak & Main Fire Hydrant'), { target: { value: 'Hydrant B' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Asset' }));
    expect(await screen.findByRole('button', { name: '+ Add Asset' })).toBeInTheDocument();
  });
});
