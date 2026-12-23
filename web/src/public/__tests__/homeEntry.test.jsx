/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { act, cleanup, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../test/fetch.js';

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

let calls;
let modules;
let me;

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
  me = () => jsonResponse({ detail: 'Not authenticated' }, 401);
  modules = () => jsonResponse({ enabled: ['utilities', 'citations', 'calendar', 'agendas'], features: {} });
  vi.stubGlobal('fetch', vi.fn(async (path, opts) => {
    const p = String(path);
    calls.push([p, opts?.body]);
    if (p === '/api/modules/public') return modules();
    if (p === '/api/me') return me();
    if (p === '/api/email-verification/confirm') return jsonResponse({ ok: true, email: 'pat@example.com' });
    if (p === '/api/payments/verify-session') return jsonResponse({ paid: true, item_type: 'bill', item_id: 1 });
    if (p.startsWith('/api/calendar/public')) return jsonResponse({ month: '2026-12', facilities: [], items: [], booked_slots: [] });
    if (p === '/api/branding') return jsonResponse({ city_title: 'Testville' });
    return jsonResponse({});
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

  it('opens a reservation page by its address with the calendar turned off', async () => {
    modules = () => jsonResponse({ enabled: ['reservations'], features: {} });
    await openHome('/reserve/no-such-thing');
    expect(await screen.findByRole('heading', { name: 'Not available' }, { timeout: 5000 })).toBeInTheDocument();
    expect(location.pathname).toBe('/reserve/no-such-thing');
    expect(document.querySelector('footer a[href="/reserve"]')).not.toBeNull();
  });

  it('sends an older program confirmation link to the program page', async () => {
    modules = () => jsonResponse({ enabled: ['reservations'], features: {} });
    await openHome('/?program=4&confirm_registration=tok#calendar');
    expect(await screen.findByRole('button', { name: 'Confirm My Spot' }, { timeout: 5000 })).toBeInTheDocument();
    expect(location.pathname).toBe('/reserve/program-4');
    expect(location.search).toBe('?program=4&confirm_registration=tok');
  });

  it('verifies an email address only when the signed-in owner confirms', async () => {
    me = () => jsonResponse({ id: 5, username: 'pat', email: 'pat@example.com', role: 'applicant', permissions: [] });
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

  it('opens on City Info, listed first, and on everything when a city has none', async () => {
    modules = () => jsonResponse({ enabled: ['communications', 'permits'], features: {} });
    await openHome('/');
    const group = await screen.findByRole('group', { name: 'Filter city services by category' });
    const chips = [...group.querySelectorAll('button')].map((b) => b.textContent);
    expect(chips[0]).toBe('City Info');
    expect(chips.at(-1)).toBe('All Services');
    expect(screen.getByRole('button', { name: 'City Info' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.queryByRole('button', { name: 'Permits & Fees' })).toBeNull();
    act(() => roots.splice(0).forEach((root) => root.unmount()));

    modules = () => jsonResponse({ enabled: ['permits'], features: {} });
    await openHome('/');
    expect(await screen.findByRole('button', { name: 'All Services' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('does not offer services that are turned off', async () => {
    await openHome('/');
    await waitFor(() => expect(document.querySelector('footer a[href="/agendas"]')).not.toBeNull());
    await waitFor(() => expect(document.querySelector('footer a[href="/records"]')).toBeNull());
  });

  it.each([
    ['/notices', 'City News', 'Bids & RFPs'],
    ['/notices', 'City News', 'Job Openings'],
    ['/directory', /^FAQs \(/, /^Local Business & Resources \(/],
  ])('hides what is turned off under Website & Communications on %s', async (url, shown, hidden) => {
    modules = () => jsonResponse({
      enabled: ['communications'],
      features: { communications: { bids: false, jobs: false, resources: false } },
    });
    await openHome(url);
    await screen.findByText(shown, {}, { timeout: 3000 });
    expect(screen.queryByText(hidden)).toBeNull();
  });

  it('says so when services cannot be loaded', async () => {
    modules = () => jsonResponse({ detail: 'x' }, 500);
    await openHome('/');
    expect(await screen.findByText(/City services could not be loaded/)).toBeInTheDocument();
  });

  it('explains an address that does not exist', async () => {
    await openHome('/no-such-page');
    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument();
  });

  it('offers permit status lookup on the permits page', async () => {
    modules = () => jsonResponse({ enabled: ['permits'], features: {} });
    await openHome('/permits#permit-status');
    // The permits page loads on demand, which can take more than the default second on a busy machine.
    await waitFor(() => expect(document.querySelector('#permit-status input')).not.toBeNull(), { timeout: 5000 });
  });

  it('leaves focus in the sign-in dialog when page details finish loading', async () => {
    await openHome('/?next=%2Fapp%2Fpermits-apply%3Ftype%3D3%26use%3D7');
    const dialog = await screen.findByRole('dialog');
    dialog.querySelector('input').focus();
    await waitFor(() => expect(document.title).toContain('Testville'));
    expect(dialog.contains(document.activeElement)).toBe(true);
  });
});
