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

  it('asks for the code of an authenticator app when the server wants one', async () => {
    const sent = [];
    vi.stubGlobal('fetch', vi.fn(async (url, opts) => {
      if (url === '/api/auth/sso-providers') return jsonResponse({});
      if (url !== '/api/reauth') return jsonResponse(REAUTH, 403);
      sent.push(JSON.parse(opts.body).totp_code);
      return sent.at(-1) ? jsonResponse({ detail: 'Wrong code' }, 401)
        : new Response('{"detail":"Code, please"}', { status: 401, headers: { 'X-TOTP-Required': 'true' } });
    }));
    render(<ToastProvider><p>page</p></ToastProvider>);
    act(() => { api('/api/users/3', { method: 'PATCH', body: '{}' }).catch(() => {}); });
    fireEvent.change(await screen.findByLabelText('Password (required)'), { target: { value: 'right' } });
    expect(screen.queryByLabelText(/code/i)).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }));
    expect(await screen.findByText('Enter the 6-digit code from your authenticator app.')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/code/i), { target: { value: '123456' } });
    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }));
    expect(await screen.findByText('Wrong code')).toBeInTheDocument();
    expect(screen.getByLabelText(/code/i)).toBeInTheDocument();
    expect(sent).toEqual(['', '123456']);
  });

  describe('with Microsoft 365', () => {
    /** Opens the dialog over a half-filled form. `accounts` says who is signed in, each time somebody asks. */
    const start = async (accounts) => {
      const confirmed = { yet: false };
      vi.stubGlobal('fetch', vi.fn(async (url) => {
        if (url === '/api/auth/sso-providers') return jsonResponse({ o365_enabled: true });
        if (url === '/api/me') {
          const username = accounts.shift();
          return username ? jsonResponse({ username }) : jsonResponse({}, 401);
        }
        return confirmed.yet ? jsonResponse({ saved: true }) : jsonResponse(REAUTH, 403);
      }));
      render(<ToastProvider><input aria-label="First name" /></ToastProvider>);
      fireEvent.change(screen.getByLabelText('First name'), { target: { value: 'Robin' } });
      let pending;
      act(() => { pending = api('/api/users', { method: 'POST', body: '{}' }); });
      pending.catch(() => {});
      const link = await screen.findByRole('link', { name: /Confirm with Microsoft 365/ });
      expect(link).toHaveAttribute('target', '_blank');
      expect(link).toHaveAttribute('href', '/api/auth/o365/reauth?next=%2Fapi%2Fauth%2Fo365%2Fconfirmed');
      expect(screen.queryByRole('button', { name: 'Continue' })).toBeNull();
      link.addEventListener('click', (e) => e.preventDefault());
      fireEvent.click(link);
      confirmed.yet = true;
      fireEvent.click(await screen.findByRole('button', { name: 'Continue' }));
      return pending;
    };

    it('confirms in another tab, so the form keeps what was typed', async () => {
      await expect(start(['pat', 'pat'])).resolves.toEqual({ saved: true });
      expect(screen.getByLabelText('First name')).toHaveValue('Robin');
    });

    it.each([[['pat', 'sam'], /signed in as sam, not pat/], [['pat', ''], /no longer signed in/]])('saves nothing for another account (%s)', async (accounts, words) => {
      const saving = start(accounts);
      saving.catch(() => {}); // refused once the page is gone
      expect(await screen.findByText(words)).toHaveAttribute('role', 'alert');
      expect(fetch.mock.calls.filter(([url]) => url === '/api/users')).toHaveLength(1);
    });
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
