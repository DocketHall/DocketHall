/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { act, cleanup, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

let calls;
let modules;
let me;

// home.jsx mounts itself, so cleanup() does not know about its root. Keep each
// one to unmount, or React can still be rendering after jsdom is torn down.
const roots = vi.hoisted(() => []);
vi.mock('react-dom/client', async (importOriginal) => {
  const actual = await importOriginal();
  const createRoot = (...args) => {
    const root = actual.createRoot(...args);
    roots.push(root);
    return root;
  };
  return { ...actual, createRoot };
});

async function openHome(url) {
  history.replaceState(null, '', url);
  const root = document.createElement('div');
  root.id = 'home-root';
  document.body.replaceChildren(root);
  vi.resetModules();
  await import('../../home.jsx');
}

beforeEach(() => {
  calls = [];
  me = () => json({ detail: 'Not authenticated' }, 401);
  modules = () => json({ enabled: ['utilities', 'citations', 'calendar', 'agendas'], features: {} });
  vi.stubGlobal('fetch', vi.fn(async (path, opts) => {
    const p = String(path);
    calls.push([p, opts?.body]);
    if (p === '/api/modules/public') return modules();
    if (p === '/api/me') return me();
    if (p === '/api/email-verification/confirm') return json({ ok: true, email: 'pat@example.com' });
    if (p === '/api/payments/verify-session') return json({ paid: true, item_type: 'bill', item_id: 1 });
    if (p.startsWith('/api/calendar/public')) return json({ month: '2026-12', facilities: [], items: [], booked_slots: [] });
    if (p === '/api/branding') return json({ city_title: 'Testville' });
    return json({});
  }));
});

afterEach(() => {
  act(() => roots.splice(0).forEach((root) => root.unmount()));
  cleanup();
  vi.unstubAllGlobals();
  document.body.replaceChildren();
});

describe('public entry page', () => {
  it.each(['pay', 'calendar'])('confirms a Stripe payment on return to #%s', async (tab) => {
    await openHome(`/?payment=success&session_id=cs_test_1#${tab}`);
    await waitFor(() => {
      const verify = calls.find(([p]) => p === '/api/payments/verify-session');
      expect(verify && JSON.parse(verify[1])).toEqual({ session_id: 'cs_test_1' });
    }, { timeout: 5000 });
    expect(location.pathname).toBe(`/${tab}`);
  });

  it('verifies an email address only when the signed-in owner confirms', async () => {
    me = () => json({ id: 5, username: 'pat', email: 'pat@example.com', role: 'applicant', permissions: [] });
    await openHome('/?verify_email=abcdefghijklmnop1234');
    const button = await screen.findByRole('button', { name: 'Confirm email address' });
    expect(calls.some(([p]) => p === '/api/email-verification/confirm')).toBe(false);
    fireEvent.click(button);
    expect(await screen.findByText(/verified successfully/)).toBeInTheDocument();
    const sent = calls.find(([p]) => p === '/api/email-verification/confirm');
    expect(JSON.parse(sent[1])).toEqual({ token: 'abcdefghijklmnop1234' });
  });

  it('asks a signed-out visitor to sign in before verifying an email address', async () => {
    await openHome('/?verify_email=abcdefghijklmnop1234');
    expect(await screen.findByText(/sign in to the account you created/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Confirm email address' })).toBeNull();
    expect(calls.some(([p]) => p === '/api/email-verification/confirm')).toBe(false);
  });

  it('does not offer services that are turned off', async () => {
    await openHome('/');
    await waitFor(() => expect(document.querySelector('footer a[href="/agendas"]')).not.toBeNull());
    await waitFor(() => expect(document.querySelector('footer a[href="/records"]')).toBeNull());
  });

  it('says so when services cannot be loaded', async () => {
    modules = () => json({ detail: 'x' }, 500);
    await openHome('/');
    expect(await screen.findByText(/City services could not be loaded/)).toBeInTheDocument();
  });

  it('explains an address that does not exist', async () => {
    await openHome('/no-such-page');
    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument();
  });

  it('offers permit status lookup on the permits page', async () => {
    modules = () => json({ enabled: ['permits'], features: {} });
    await openHome('/permits#permit-status');
    await waitFor(() => expect(document.querySelector('#permit-status input')).not.toBeNull());
  });

  it('leaves focus in the sign-in dialog when page details finish loading', async () => {
    await openHome('/?next=%2Fapp%2Fpermits-apply%3Ftype%3D3%26use%3D7');
    const dialog = await screen.findByRole('dialog');
    dialog.querySelector('input').focus();
    await waitFor(() => expect(document.title).toContain('Testville'));
    expect(dialog.contains(document.activeElement)).toBe(true);
  });
});
