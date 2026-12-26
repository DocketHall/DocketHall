import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../../test/fetch.js';
import AssetsManageTab from '../AssetsManageTab.jsx';

describe('AssetsManageTab', () => {
  let fetchSpy;

  beforeEach(() => { window.confirm = vi.fn(() => true); });

  afterEach(() => vi.restoreAllMocks());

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
});
