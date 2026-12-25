/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { render, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../test/fetch.js';
import ActionGavel from '../ActionGavel.jsx';
import { api, clearClientSessionCaches, downloadBackupArchive, signOut, holdSignInRedirect } from '../api.js';
import { ToastProvider } from '../toast.jsx';

describe('clearClientSessionCaches', () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('removes inspector localStorage keys, permit sessionStorage keys, and shell cache', async () => {
    localStorage.setItem('dockethall_inspector_queue_cache_v1', '[]');
    localStorage.setItem('dockethall_inspector_parcels_v1', '{}');
    localStorage.setItem('dockethall_inspector_drafts_v1', '{}');
    sessionStorage.setItem('dockethall_permit_draft_id', '42');
    sessionStorage.setItem('dockethall_permit_prefill', '{"title":"Deck"}');

    const deleteMock = vi.fn().mockResolvedValue(true);
    vi.stubGlobal('caches', { delete: deleteMock });

    clearClientSessionCaches();

    expect(localStorage.getItem('dockethall_inspector_queue_cache_v1')).toBeNull();
    expect(localStorage.getItem('dockethall_inspector_parcels_v1')).toBeNull();
    expect(localStorage.getItem('dockethall_inspector_drafts_v1')).toBeNull();
    expect(sessionStorage.getItem('dockethall_permit_draft_id')).toBeNull();
    expect(sessionStorage.getItem('dockethall_permit_prefill')).toBeNull();
    expect(deleteMock).toHaveBeenCalledWith('dockethall-shell-v1');
  });

  it('clears client session caches on 401 response in api()', async () => {
    localStorage.setItem('dockethall_inspector_drafts_v1', '{"1":{}}');
    sessionStorage.setItem('dockethall_permit_prefill', '{"title":"Fence"}');
    const deleteMock = vi.fn().mockResolvedValue(true);
    vi.stubGlobal('caches', { delete: deleteMock });
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ status: 401 }));

    const replaceMock = vi.fn();
    vi.stubGlobal('location', { hash: '#/app/permits', replace: replaceMock });

    await expect(api('/api/permits')).rejects.toThrow('Session expired');
    expect(localStorage.getItem('dockethall_inspector_drafts_v1')).toBeNull();
    expect(sessionStorage.getItem('dockethall_permit_prefill')).toBeNull();
    expect(deleteMock).toHaveBeenCalledWith('dockethall-shell-v1');
    expect(replaceMock).toHaveBeenCalledWith('/?next=%2Fapp%23%2Fapp%2Fpermits');
  });

  it('stays on the page for a 401 while the redirect is held, then leaves again', async () => {
    vi.stubGlobal('caches', { delete: vi.fn().mockResolvedValue(true) });
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 401, json: async () => ({ detail: 'Not authenticated' }) }));
    const replaceMock = vi.fn();
    vi.stubGlobal('location', { replace: replaceMock });

    const release = holdSignInRedirect();
    await expect(api('/api/ai/status')).rejects.toThrow('Not authenticated');
    expect(replaceMock).not.toHaveBeenCalled();
    release();

    await expect(api('/api/ai/status')).rejects.toThrow('Session expired');
    expect(replaceMock).toHaveBeenCalledTimes(1);
  });

  it('clears client session caches on 401 response in _downloadZipResponse', async () => {
    localStorage.setItem('dockethall_inspector_drafts_v1', '{"1":{}}');
    sessionStorage.setItem('dockethall_permit_prefill', '{"title":"Fence"}');
    const deleteMock = vi.fn().mockResolvedValue(true);
    vi.stubGlobal('caches', { delete: deleteMock });
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ status: 401 }));

    const replaceMock = vi.fn();
    vi.stubGlobal('location', { replace: replaceMock });

    await expect(downloadBackupArchive()).resolves.toBeUndefined();
    expect(localStorage.getItem('dockethall_inspector_drafts_v1')).toBeNull();
    expect(sessionStorage.getItem('dockethall_permit_prefill')).toBeNull();
    expect(deleteMock).toHaveBeenCalledWith('dockethall-shell-v1');
    expect(replaceMock).toHaveBeenCalledWith('/');
  });
});

describe('session handling', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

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
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ ok: true })));
    expect(await signOut()).toBe(true);
  });

  it('background polling reports an expired session without leaving the page', async () => {
    const replace = vi.spyOn(window.history, 'pushState');
    const expired = vi.fn();
    window.addEventListener('dockethall:session-expired', expired);
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse({ detail: 'Not authenticated' }, 401)));
    render(<ToastProvider><ActionGavel me={{ id: 1 }} /></ToastProvider>);
    await waitFor(() => expect(expired).toHaveBeenCalled());
    expect(fetch.mock.calls[0][0]).toBe('/api/notifications/pending');
    window.removeEventListener('dockethall:session-expired', expired);
    replace.mockRestore();
  });
});
