import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fetchBrandingWithRetry, loadCachedBranding } from '../theme.js';

describe('branding cache and retry helpers', () => {
  beforeEach(() => {
    const store = new Map();
    vi.stubGlobal('localStorage', {
      getItem: (k) => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, String(v)),
      removeItem: (k) => store.delete(k),
    });
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('retries failed /api/branding requests and caches successful response', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: false, status: 503 })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ city_title: 'City of Birchwood', theme_primary: '#2d4a2d' }),
      });
    vi.stubGlobal('fetch', fetchMock);

    const onSuccess = vi.fn();
    const cancel = fetchBrandingWithRetry(onSuccess, { delays: [100, 200] });

    await vi.advanceTimersByTimeAsync(0);
    expect(onSuccess).not.toHaveBeenCalled();

    await vi.advanceTimersByTimeAsync(100);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(onSuccess).toHaveBeenCalledWith({ city_title: 'City of Birchwood', theme_primary: '#2d4a2d' });
    expect(loadCachedBranding().city_title).toBe('City of Birchwood');
    cancel();
  });
});
