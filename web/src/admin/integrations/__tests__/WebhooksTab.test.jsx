import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../../test/fetch.js';
import WebhooksTab from '../WebhooksTab.jsx';

describe('WebhooksTab', () => {
  let fetchSpy;

  beforeEach(() => { window.confirm = vi.fn(() => true); });

  afterEach(() => vi.restoreAllMocks());

  it('WebhooksTab sends valid JSON when creating a webhook', async () => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
      if (url === '/api/integrations/webhooks' && (!opts || !opts.method || opts.method === 'GET')) {
        return jsonResponse({ events: [{ key: 'work_order.created', label: 'WO Created' }], webhooks: [], recent_deliveries: [] });
      }
      if (url === '/api/integrations/webhooks' && opts?.method === 'POST') {
        return jsonResponse({ id: 1, name: 'Zapier', signing_secret: 'whsec_test' }, 201);
      }
      return jsonResponse({});
    });

    render(<WebhooksTab />);
    fireEvent.change(screen.getByPlaceholderText('e.g. Accounting / Zapier Sync'), { target: { value: 'Zapier' } });
    fireEvent.change(screen.getByPlaceholderText('https://hooks.example.com/dockethall'), { target: { value: 'https://hooks.example.com/test' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add Outbound Webhook' }));

    await waitFor(() => {
      const postCall = fetchSpy.mock.calls.find(([u, o]) => u === '/api/integrations/webhooks' && o?.method === 'POST');
      expect(postCall).toBeTruthy();
      expect(typeof postCall[1].body).toBe('string');
      expect(JSON.parse(postCall[1].body)).toMatchObject({ name: 'Zapier', target_url: 'https://hooks.example.com/test' });
    });
  });
});
