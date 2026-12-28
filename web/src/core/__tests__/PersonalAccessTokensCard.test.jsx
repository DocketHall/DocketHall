/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import PersonalAccessTokensCard from '../myAccount/PersonalAccessTokensCard.jsx';
import { ToastProvider } from '../toast.jsx';

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('PersonalAccessTokensCard', () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    global.fetch = originalFetch;
  });

  it('lists tokens, creates a scoped read-only token, and reveals the secret once', async () => {
    let created = false;
    global.fetch = vi.fn(async (url, opts = {}) => {
      if (url === '/api/my-account/tokens' && (!opts.method || opts.method === 'GET')) {
        return jsonResponse({
          tokens: created
            ? [
                {
                  id: 2,
                  name: 'MCP Client',
                  token_prefix: 'dh_pat_abc1234',
                  scopes: ['agendas.view'],
                  access_mode: 'read',
                  status: 'active',
                  created_at: '2026-12-28T10:00:00Z',
                  expires_at: '2027-03-28T10:00:00Z',
                  last_used_at: null,
                  last_used_ip: '',
                  revoked_at: null,
                },
              ]
            : [],
          available_scopes: [
            { key: 'agendas.view', label: 'View Agendas' },
            { key: 'permits.manage', label: 'Manage Permits' },
          ],
          max_tokens: 10,
          default_expiry_days: 90,
          max_expiry_days: 365,
        });
      }
      if (url === '/api/my-account/tokens' && opts.method === 'POST') {
        created = true;
        const body = JSON.parse(opts.body);
        expect(body).toEqual({
          name: 'MCP Client',
          scopes: ['agendas.view'],
          access_mode: 'read',
          expires_in_days: 90,
        });
        return jsonResponse(
          {
            token: {
              id: 2,
              name: 'MCP Client',
              token_prefix: 'dh_pat_abc1234',
              scopes: ['agendas.view'],
              access_mode: 'read',
              status: 'active',
              created_at: '2026-12-28T10:00:00Z',
              expires_at: '2027-03-28T10:00:00Z',
              last_used_at: null,
              last_used_ip: '',
              revoked_at: null,
            },
            secret: 'dh_pat_abc1234_secretvalue',
          },
          201,
        );
      }
      return jsonResponse({ detail: 'Not found' }, 404);
    });

    render(
      <ToastProvider>
        <PersonalAccessTokensCard />
      </ToastProvider>,
    );

    expect(await screen.findByText('You have no personal access tokens yet.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Create Token' }));
    fireEvent.change(screen.getByLabelText(/Token name/i), { target: { value: 'MCP Client' } });
    fireEvent.click(screen.getByLabelText('View Agendas'));
    fireEvent.click(screen.getAllByRole('button', { name: 'Create Token' })[0]);

    expect(await screen.findByText('dh_pat_abc1234_secretvalue')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('MCP Client')).toBeInTheDocument();
    });
  });
});
