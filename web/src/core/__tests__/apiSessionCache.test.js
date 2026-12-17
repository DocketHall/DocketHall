import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api, clearClientSessionCaches, downloadBackupArchive } from '../api.js';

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
