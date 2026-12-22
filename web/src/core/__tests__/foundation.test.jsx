/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useState } from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, api, clearClientSessionCaches, formatApiError, formatDate, formatDateOnly, signOut } from '../api.js';
import ActionGavel from '../ActionGavel.jsx';
import { resolveActionItems } from '../actionItemsUtils.js';
import ModalDialog from '../ModalDialog.jsx';
import { searchResultHref } from '../PublicChrome.jsx';
import RichTextEditor from '../RichTextEditor.jsx';
import { safeAppRedirectPath } from '../safeUrl.js';
import { ToastProvider } from '../toast.jsx';
import { APP_NAVIGATED_EVENT, pushAppUrl } from '../useUrlTab.js';

const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
const REAUTH = { detail: 'Recent password confirmation required. Please re-authenticate and retry.' };

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe('formatApiError', () => {
  it('turns validation error lists into text', () => {
    expect(formatApiError({ detail: [{ msg: 'Value error, Please enter a valid email address' }, { msg: 'Field required' }] }))
      .toBe('Please enter a valid email address; Field required');
    expect(formatApiError({ detail: 'Nope' })).toBe('Nope');
    expect(formatApiError({ detail: [{ odd: 1 }] }, 'Failed')).toBe('Failed');
    expect(formatApiError({}, 'Failed')).toBe('Failed');
    expect(formatApiError(null, 'Failed')).toBe('Failed');
  });
});

describe('formatDateOnly', () => {
  it('shows the same calendar day in every time zone', () => {
    const expected = new Date(2026, 11, 21).toLocaleDateString();
    expect(formatDateOnly('2026-12-21')).toBe(expected);
    expect(formatDate('2026-12-21')).toBe(expected);
    expect(formatDateOnly('')).toBe('');
    expect(formatDateOnly('TBD')).toBe('TBD');
  });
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
        return ok ? json({ reauthenticated: true }) : json({ detail: 'Invalid password' }, 401);
      }
      if (url === '/api/auth/sso-providers') return json({ o365_enabled: false });
      return confirmed ? json({ saved: true }) : json(REAUTH, 403);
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
    vi.stubGlobal('fetch', vi.fn(async (url) => (url === '/api/auth/sso-providers' ? json({}) : json(REAUTH, 403))));
    render(<ToastProvider><p>page</p></ToastProvider>);
    let pending;
    act(() => { pending = api('/api/users/3', { method: 'DELETE' }); });
    pending.catch(() => {});
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }));
    await expect(pending).rejects.toThrow(/password confirmation required/i);
  });
});

describe('unhandled API failures', () => {
  it('are shown to the user', async () => {
    render(<ToastProvider><p>page</p></ToastProvider>);
    const event = new Event('unhandledrejection', { cancelable: true });
    event.reason = new ApiError('Section number already exists', 409);
    act(() => { window.dispatchEvent(event); });
    expect(await screen.findByRole('alert')).toHaveTextContent('Section number already exists');
    expect(event.defaultPrevented).toBe(true);
  });
});

describe('session handling', () => {
  it('keeps unsynced per-user inspection drafts but clears cached copies', () => {
    localStorage.setItem('dockethall_inspector_drafts_v2_t_5', '{"1":{}}');
    localStorage.setItem('dockethall_inspector_queue_cache_v2_t_5', '[]');
    clearClientSessionCaches();
    expect(localStorage.getItem('dockethall_inspector_drafts_v2_t_5')).toBe('{"1":{}}');
    expect(localStorage.getItem('dockethall_inspector_queue_cache_v2_t_5')).toBeNull();
  });

  it('does not claim a failed sign-out worked', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    expect(await signOut()).toBe(false);
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json({ ok: true })));
    expect(await signOut()).toBe(true);
  });

  it('background polling reports an expired session without leaving the page', async () => {
    const replace = vi.spyOn(window.history, 'pushState');
    const expired = vi.fn();
    window.addEventListener('dockethall:session-expired', expired);
    vi.stubGlobal('fetch', vi.fn(async () => json({ detail: 'Not authenticated' }, 401)));
    render(<ToastProvider><ActionGavel me={{ id: 1 }} /></ToastProvider>);
    await waitFor(() => expect(expired).toHaveBeenCalled());
    expect(fetch.mock.calls[0][0]).toBe('/api/notifications/pending');
    window.removeEventListener('dockethall:session-expired', expired);
    replace.mockRestore();
  });
});

describe('ModalDialog', () => {
  it('does not submit the page form around it', () => {
    const outer = vi.fn((e) => e.preventDefault());
    const inner = vi.fn((e) => e.preventDefault());
    render(
      <form onSubmit={outer}>
        <ModalDialog ariaLabel="Inner" onClose={() => {}}>
          <form onSubmit={inner}><button type="submit">Insert</button></form>
        </ModalDialog>
      </form>,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Insert' }));
    expect(inner).toHaveBeenCalledTimes(1);
    expect(outer).not.toHaveBeenCalled();
  });

  it('ignores a drag that ends on the backdrop', () => {
    const onClose = vi.fn();
    render(<ModalDialog ariaLabel="D" onClose={onClose}><input aria-label="Name" /></ModalDialog>);
    const backdrop = screen.getByRole('dialog');
    fireEvent.mouseDown(screen.getByLabelText('Name'));
    fireEvent.click(backdrop);
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.mouseDown(backdrop);
    fireEvent.click(backdrop);
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});

function Editor({ initial, onOuterClose }) {
  const [text, setText] = useState(initial);
  const editor = <RichTextEditor id="body" label="Body" value={text} onChange={setText} />;
  return onOuterClose ? <ModalDialog ariaLabel="Edit" onClose={onOuterClose}>{editor}</ModalDialog> : editor;
}

describe('RichTextEditor', () => {
  it('keeps typed text when a line button is pressed with nothing selected', () => {
    render(<Editor initial={'Intro\nOffice hours are 9 to 5'} />);
    const ta = screen.getByLabelText('Body');
    ta.setSelectionRange(ta.value.length, ta.value.length);
    fireEvent.click(screen.getByRole('button', { name: /Heading 2/ }));
    expect(ta.value).toBe('Intro\n## Office hours are 9 to 5');
  });

  it('Escape closes only the colour picker, not the dialog around it', () => {
    const onClose = vi.fn();
    render(<Editor initial="x" onOuterClose={onClose} />);
    fireEvent.click(screen.getByRole('button', { name: 'A — Text Color' }));
    fireEvent.keyDown(document.activeElement, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'Choose text color' })).toBeNull();
    expect(onClose).not.toHaveBeenCalled();
  });
});

describe('navigation helpers', () => {
  it('pushAppUrl announces the change', () => {
    const seen = vi.fn();
    window.addEventListener(APP_NAVIGATED_EVENT, seen);
    pushAppUrl('/app/citations-manage/ledger');
    expect(location.pathname).toBe('/app/citations-manage/ledger');
    expect(seen).toHaveBeenCalledTimes(1);
    window.removeEventListener(APP_NAVIGATED_EVENT, seen);
  });

  it('search results always lead somewhere', () => {
    expect(searchResultHref({ tab: 'agendas', id: 7 })).toBe('/agendas/7');
    expect(searchResultHref({ tab: 'blog', slug: 'a b' })).toBe('/blog/a%20b');
    expect(searchResultHref({ tab: 'pages', href: 'https://example.gov/' })).toBe('https://example.gov/');
    expect(searchResultHref({ tab: 'pages', href: 'javascript:alert(1)' })).toBe('/pages');
  });

  it('allows returning to the portal and code pages after sign-in', () => {
    expect(safeAppRedirectPath('/app/permits-apply?type=3&use=7')).toBe('/app/permits-apply?type=3&use=7');
    expect(safeAppRedirectPath('/portal')).toBe('/portal');
    expect(safeAppRedirectPath('//evil.example')).toBe('/app');
  });
});

describe('resolveActionItems', () => {
  it('sends batches the API will process in full', async () => {
    const sizes = [];
    vi.stubGlobal('fetch', vi.fn(async (_u, o) => { sizes.push(JSON.parse(o.body).item_keys.length); return json({ ok: true }); }));
    await resolveActionItems(Array.from({ length: 230 }, (_, i) => `k:${i}`));
    expect(sizes).toEqual([100, 100, 30]);
  });
});
