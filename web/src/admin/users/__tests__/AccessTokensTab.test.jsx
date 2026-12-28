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
import AccessTokensTab from '../AccessTokensTab.jsx';
import { ToastProvider } from '../../../core/toast.jsx';

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('AccessTokensTab', () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    global.fetch = originalFetch;
  });

  it('lists tokens across users and revokes an active token', async () => {
    let revoked = false;
    global.fetch = vi.fn(async (url, opts = {}) => {
      if (url === '/api/admin/tokens' && (!opts.method || opts.method === 'GET')) {
        return jsonResponse({
          tokens: [
            {
              id: 7,
              user_id: 3,
              username: 'jdoe',
              user_email: 'jdoe@example.gov',
              user_role: 'admin_staff',
              user_active: true,
              name: 'MCP Client',
              token_prefix: 'dh_pat_xyz1234',
              scopes: ['agendas.view'],
              access_mode: 'read',
              status: revoked ? 'revoked' : 'active',
              created_at: '2026-12-28T10:00:00Z',
              expires_at: '2027-03-28T10:00:00Z',
              last_used_at: null,
              last_used_ip: '',
              revoked_at: revoked ? '2026-12-28T11:00:00Z' : null,
            },
          ],
        });
      }
      if (url === '/api/admin/tokens/7' && opts.method === 'DELETE') {
        revoked = true;
        return jsonResponse({ ok: true });
      }
      return jsonResponse({ detail: 'Not found' }, 404);
    });

    render(
      <ToastProvider>
        <AccessTokensTab />
      </ToastProvider>,
    );

    expect(await screen.findByText('jdoe')).toBeInTheDocument();
    expect(screen.getByText('MCP Client')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: "Revoke jdoe's token MCP Client" }));
    await waitFor(() => {
      expect(screen.getByText('No personal access tokens match your filter.')).toBeInTheDocument();
    });
  });
});
