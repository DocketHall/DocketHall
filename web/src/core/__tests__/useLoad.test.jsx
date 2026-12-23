/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useLoad } from '../useLoad.js';

describe('useLoad', () => {
  it.each([[false, true], [true, false]])('with quiet %s, is loading during a reload: %s', async (quiet, during) => {
    let finish = () => {};
    const load = vi.fn(() => Promise.resolve());
    const { result } = renderHook(() => useLoad(load, 'Failed', { quiet }));
    await waitFor(() => expect(result.current.loading).toBe(false));

    load.mockImplementation(() => new Promise((resolve) => { finish = resolve; }));
    act(() => { result.current.reload(); });
    expect(result.current.loading).toBe(during);
    await act(async () => finish());
    expect(result.current.loading).toBe(false);
  });
});
