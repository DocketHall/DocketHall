/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../test/fetch.js';
import { api } from '../api.js';
import { ToastProvider } from '../toast.jsx';

const REAUTH = { detail: 'Recent password confirmation required. Please re-authenticate and retry.' };

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe('password re-confirmation', () => {
  it('asks for the password, then retries the original request', async () => {
    const calls = [];
    let confirmed = false;
    vi.stubGlobal('fetch', vi.fn(async (url, opts) => {
      calls.push([url, opts?.body]);
      if (url === '/api/reauth') {
        const ok = JSON.parse(opts.body).password === 'right';
        confirmed = ok;
        return ok ? jsonResponse({ reauthenticated: true }) : jsonResponse({ detail: 'Invalid password' }, 401);
      }
      if (url === '/api/auth/sso-providers') return jsonResponse({ o365_enabled: false });
      return confirmed ? jsonResponse({ saved: true }) : jsonResponse(REAUTH, 403);
    }));
    render(<ToastProvider><p>page</p></ToastProvider>);
    let pending;
    act(() => { pending = api('/api/users/3', { method: 'PATCH', body: JSON.stringify({ is_active: false }) }); });

    const pw = await screen.findByLabelText('Password (required)');
    fireEvent.change(pw, { target: { value: 'wrong' } });
    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }));
    expect(await screen.findByText('Invalid password')).toBeInTheDocument();

    fireEvent.change(pw, { target: { value: 'right' } });
    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }));
    await expect(pending).resolves.toEqual({ saved: true });
    expect(calls.filter(([u]) => u === '/api/users/3').map(([, b]) => b)).toEqual(['{"is_active":false}', '{"is_active":false}']);
  });

  it('reports the original refusal when cancelled', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url) => (url === '/api/auth/sso-providers' ? jsonResponse({}) : jsonResponse(REAUTH, 403))));
    render(<ToastProvider><p>page</p></ToastProvider>);
    let pending;
    act(() => { pending = api('/api/users/3', { method: 'DELETE' }); });
    pending.catch(() => {});
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }));
    await expect(pending).rejects.toThrow(/password confirmation required/i);
  });
});
