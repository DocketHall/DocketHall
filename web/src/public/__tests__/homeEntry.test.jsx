/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { act, cleanup, fireEvent, goBack, screen, waitFor, within } from '@testing-library/react';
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
let confirmation;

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
  confirmation = () => jsonResponse({ ok: true, email: 'pat@example.com' });
  modules = () => jsonResponse({ enabled: ['utilities', 'citations', 'calendar', 'agendas'], features: {} });
  vi.stubGlobal('fetch', vi.fn(async (path, opts) => {
    const p = String(path);
    calls.push([p, opts?.body]);
    if (p === '/api/modules/public') return modules();
    if (p === '/api/me') return me();
    if (p === '/api/email-verification/confirm') return confirmation();
    if (p === '/api/payments/verify-session') return jsonResponse({ paid: true, item_type: 'bill', item_id: 1 });
    if (p === '/api/calendar/programs/public') return jsonResponse([]);
    if (p === '/api/complaints/public-log') return jsonResponse({ items: [] });
    if (p.startsWith('/api/calendar/public')) return jsonResponse({ month: '2026-12', facilities: [], items: [], booked_slots: [] });
    if (p === '/api/auth/sso-providers') return jsonResponse({ o365_enabled: true });
    if (p === '/api/docs/public') return jsonResponse([{ slug: 'pay-a-bill', title: 'Pay a bill', body: 'How to pay.' }]);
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

  it.each(['/reservations', '/services/reservations'])('says there is no page at %s, though the module has that name', async (address) => {
    modules = () => jsonResponse({ enabled: ['reservations'], features: {} });
    await openHome(address);
    expect(await screen.findByRole('heading', { name: 'Page not found' }, { timeout: 5000 })).toBeInTheDocument();
  });

  it('sends an older program confirmation link to the program page', async () => {
    modules = () => jsonResponse({ enabled: ['reservations'], features: {} });
    await openHome('/?program=4&confirm_registration=tok#calendar');
    expect(await screen.findByRole('button', { name: 'Confirm My Spot' }, { timeout: 5000 })).toBeInTheDocument();
    expect(location.pathname).toBe('/reserve/program-4');
    expect(location.search).toBe('?program=4&confirm_registration=tok');
  });

  // Links in emails sent before the code moved behind the # still work.
  it.each(['/#verify_email=', '/?verify_email='])('verifies an email address only when the signed-in owner confirms (%s)', async (link) => {
    me = () => jsonResponse({ id: 5, username: 'pat', email: 'pat@example.com', role: 'applicant', permissions: [] });
    await openHome(`${link}abcdefghijklmnop1234`);
    expect(location.href).not.toContain('abcdefghijklmnop1234');
    const button = await screen.findByRole('button', { name: 'Confirm email address' });
    expect(calls.some(([p]) => p === '/api/email-verification/confirm')).toBe(false);
    fireEvent.click(button);
    expect(await screen.findByText(/verified successfully/)).toBeInTheDocument();
    const sent = calls.find(([p]) => p === '/api/email-verification/confirm');
    expect(JSON.parse(sent[1])).toEqual({ token: 'abcdefghijklmnop1234' });
  });

  it.each([
    ['confirmed', () => jsonResponse({ ok: true, email: 'pat@example.com' }), /verified successfully/],
    ['refused', () => jsonResponse({ detail: 'This link has expired' }, 400), 'This link has expired'],
  ])('keeps the focus while an email address is confirmed, then moves it to the answer (%s)', async (_, reply, text) => {
    me = () => jsonResponse({ id: 5, username: 'pat', email: 'pat@example.com', role: 'applicant', permissions: [] });
    let finish;
    confirmation = () => new Promise((resolve) => { finish = () => resolve(reply()); });
    await openHome('/#verify_email=abcdefghijklmnop1234');
    const button = await screen.findByRole('button', { name: 'Confirm email address' });
    button.focus();
    fireEvent.click(button);
    await waitFor(() => expect(button).toHaveAttribute('aria-disabled', 'true'));
    expect(button).toBeEnabled(); // a browser takes the focus from a disabled button, which jsdom does not
    expect(document.activeElement).toBe(button);
    fireEvent.click(button);
    expect(calls.filter(([p]) => p === '/api/email-verification/confirm')).toHaveLength(1);
    await act(async () => { finish(); });
    const answer = await screen.findByText(text);
    await waitFor(() => expect(document.activeElement).not.toBe(document.body));
    expect(document.activeElement).toContainElement(answer);
    expect(document.activeElement).not.toContainElement(screen.getByRole('contentinfo'));
  });

  it('confirms nothing for somebody who answers "Not now", and lets the answer be put away', async () => {
    me = () => jsonResponse({ id: 5, username: 'pat', email: 'pat@example.com', role: 'applicant', permissions: [] });
    await openHome('/#verify_email=abcdefghijklmnop1234');
    fireEvent.click(within(await screen.findByRole('region', { name: 'Confirm your email address' })).getByRole('button', { name: 'Not now' }));
    expect(screen.queryByRole('region', { name: 'Confirm your email address' })).toBeNull();
    expect(calls.some(([p]) => p === '/api/email-verification/confirm')).toBe(false);
    act(() => roots.splice(0).forEach((root) => root.unmount()));

    await openHome('/#verify_email=abcdefghijklmnop1234');
    fireEvent.click(await screen.findByRole('button', { name: 'Confirm email address' }));
    await screen.findByText(/verified successfully/);
    expect(screen.queryByRole('region', { name: 'Confirm your email address' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss' }));
    expect(screen.queryByText(/verified successfully/)).toBeNull();
  });

  it('keeps the email confirmation for after sign-in without putting its code in an address', async () => {
    await openHome('/#verify_email=abcdefghijklmnop1234');
    const banner = await screen.findByRole('region', { name: 'Confirm your email address' });
    fireEvent.click(within(banner).getByRole('button', { name: 'Sign in' }));
    const microsoft = await screen.findByRole('link', { name: 'Sign in with Microsoft' });
    expect(microsoft.getAttribute('href')).toBe(`/api/auth/o365/login?next=${encodeURIComponent('/?confirm_email=1')}`);
    act(() => roots.splice(0).forEach((root) => root.unmount()));

    me = () => jsonResponse({ id: 5, username: 'pat', email: 'pat@example.com', role: 'applicant', permissions: [] });
    await openHome('/?confirm_email=1');
    expect(location.search).toBe('');
    fireEvent.click(await screen.findByRole('button', { name: 'Confirm email address' }));
    await screen.findByText(/verified successfully/);
    const sent = calls.find(([p]) => p === '/api/email-verification/confirm');
    expect(JSON.parse(sent[1])).toEqual({ token: 'abcdefghijklmnop1234' });
  });

  it.each(['/#reset=', '/?reset='])('sets a new password from an emailed link and clears the address (%s)', async (link) => {
    await openHome(`${link}reset-code-1234567`);
    expect(location.href).not.toContain('reset-code');
    const dialog = within(await screen.findByRole('dialog', { name: 'Choose a New Password' }));
    fireEvent.change(await dialog.findByLabelText(/^New Password/), { target: { value: 'Another-Long-Secret-7' } });
    fireEvent.change(dialog.getByLabelText(/^Confirm New Password/), { target: { value: 'Another-Long-Secret-7' } });
    fireEvent.click(dialog.getByRole('button', { name: 'Save New Password' }));
    await dialog.findByText(/Password updated/);
    const sent = calls.find(([p]) => p === '/api/password-reset/confirm');
    expect(JSON.parse(sent[1])).toEqual({ token: 'reset-code-1234567', new_password: 'Another-Long-Secret-7' });
  });

  it('opens an emailed link pasted into a tab that already shows the home page', async () => {
    await openHome('/');
    await screen.findByRole('group', { name: 'Filter city services by category' });
    act(() => {
      history.pushState(null, '', '/#reset=reset-code-1234567');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    expect(await screen.findByRole('dialog', { name: 'Choose a New Password' })).toBeInTheDocument();
    expect(location.hash).toBe('');
  });

  it('asks a signed-out visitor to sign in before verifying an email address', async () => {
    await openHome('/?verify_email=abcdefghijklmnop1234');
    expect(await screen.findByText(/sign in to the account you created/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Confirm email address' })).toBeNull();
    expect(calls.some(([p]) => p === '/api/email-verification/confirm')).toBe(false);
  });

  it('opens on City Info by default with All Services last', async () => {
    modules = () => jsonResponse({ enabled: ['communications', 'permits'], features: {} });
    await openHome('/');
    const group = await screen.findByRole('group', { name: 'Filter city services by category' });
    const chips = [...group.querySelectorAll('button')].map((b) => b.textContent);
    expect(chips[0]).toBe('City Info');
    expect(chips[chips.length - 1]).toBe('All Services');
    expect(screen.getByRole('button', { name: 'City Info' })).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(screen.getByRole('button', { name: 'All Services' }));
    expect(screen.getByRole('button', { name: 'Permits & Fees' })).toBeInTheDocument();
  });

  it('does not offer services that are turned off', async () => {
    await openHome('/');
    await waitFor(() => expect(document.querySelector('footer a[href="/agendas"]')).not.toBeNull());
    await waitFor(() => expect(document.querySelector('footer a[href="/records"]')).toBeNull());
  });

  it.each([
    ['/notices', 'City News', 'Bids & RFPs'],
    ['/notices', 'City News', 'Job Openings'],
    ['/directory', /^Boards & Commissions \(/, /^Local Business & Resources \(/],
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

  it('opens one help guide by its address', async () => {
    await openHome('/help/pay-a-bill');
    expect(await screen.findByRole('heading', { name: 'Pay a bill' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Page not found' })).toBeNull();
  });

  it('keeps no password or name after the dialog for them is closed', async () => {
    await openHome('/');
    const open = async (name) => {
      fireEvent.click((await screen.findAllByRole('button', { name }))[0]);
      return within(await screen.findByRole('dialog'));
    };
    const fill = (field, value) => { field.focus(); fireEvent.change(field, { target: { value } }); };
    let dialog = await open('Create Account');
    fill(dialog.getByLabelText(/^First Name/), 'Pat');
    fill(dialog.getByLabelText(/^Password/), 'Another-Long-Secret-7');
    fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Discard changes' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    dialog = await open('Create Account');
    expect(dialog.getByLabelText(/^First Name/)).toHaveValue('');
    expect(dialog.getByLabelText(/^Password/)).toHaveValue('');
    fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }));
    dialog = await open('Sign In');
    fill(dialog.getByLabelText(/^Password/), 'Another-Long-Secret-7');
    fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }));
    dialog = await open('Sign In');
    expect(dialog.getByLabelText(/^Password/)).toHaveValue('');
  });

  it('asks before Back or a link of the site loses what was typed', async () => {
    modules = () => jsonResponse({ enabled: ['complaints'], features: {} });
    await openHome('/');
    const link = await waitFor(() => {
      const found = document.querySelector('a[href="/complaints"]');
      expect(found).not.toBeNull();
      return found;
    });
    fireEvent.click(link);
    const type = async (value) => {
      const field = await screen.findByLabelText(/^Maintenance Issue Description/, {}, { timeout: 5000 });
      field.focus();
      fireEvent.change(field, { target: { value } });
    };
    const asked = () => screen.findByRole('dialog', { name: 'Leave without saving?' });
    const home = () => fireEvent.click(document.querySelector('header a[href="/"]'));
    await type('Tall grass');
    home();
    fireEvent.click(within(await asked()).getByRole('button', { name: 'Keep editing' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(location.pathname).toBe('/complaints');

    await goBack();
    fireEvent.click(within(await asked()).getByRole('button', { name: 'Keep editing' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(location.pathname).toBe('/complaints');
    const leaving = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(leaving);
    expect(leaving.defaultPrevented).toBe(true);

    home();
    fireEvent.click(within(await asked()).getByRole('button', { name: 'Discard changes' }));
    await waitFor(() => expect(location.pathname).toBe('/'));
  }, 20000);

  it('does not ask about a number that was only looked up', async () => {
    modules = () => jsonResponse({ enabled: ['permits'], features: {} });
    await openHome('/permits#permit-status');
    const field = await waitFor(() => {
      const found = document.querySelector('#permit-status input');
      expect(found).not.toBeNull();
      return found;
    }, { timeout: 5000 });
    field.focus();
    fireEvent.change(field, { target: { value: 'PRM-1' } });
    fireEvent.click(document.querySelector('header a[href="/"]'));
    await waitFor(() => expect(location.pathname).toBe('/'));
    expect(screen.queryByRole('dialog')).toBeNull();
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

  it.each([
    ['/code', '/codification'],
    ['/code/101', '/codification/101'],
    ['/code?sec=101#sub-a', '/codification?sec=101#sub-a'],
    ['/code?ch=1XX', '/codification?ch=1XX'],
  ])('opens %s on the City Code page as %s', async (from, expected) => {
    modules = () => jsonResponse({ enabled: ['codification'], features: {} });
    await openHome(from);
    await waitFor(() => expect(location.pathname + location.search + location.hash).toBe(expected));
  });
});
