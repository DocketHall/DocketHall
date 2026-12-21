/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { cleanup, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

let calls;
let modules;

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
  modules = () => json({ enabled: ['utilities', 'citations', 'calendar', 'agendas'], features: {} });
  vi.stubGlobal('fetch', vi.fn(async (path, opts) => {
    const p = String(path);
    calls.push([p, opts?.body]);
    if (p === '/api/modules/public') return modules();
    if (p === '/api/me') return json({ detail: 'Not authenticated' }, 401);
    if (p === '/api/payments/verify-session') return json({ paid: true, item_type: 'bill', item_id: 1 });
    if (p.startsWith('/api/calendar/public')) return json({ month: '2026-12', facilities: [], items: [], booked_slots: [] });
    if (p === '/api/branding') return json({ city_title: 'Testville' });
    return json({});
  }));
});

afterEach(() => {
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

  it('leaves focus in the sign-in dialog when page details finish loading', async () => {
    await openHome('/?next=%2Fapp%2Fpermits-apply%3Ftype%3D3%26use%3D7');
    const dialog = await screen.findByRole('dialog');
    dialog.querySelector('input').focus();
    await waitFor(() => expect(document.title).toContain('Testville'));
    expect(dialog.contains(document.activeElement)).toBe(true);
  });
});
