/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { renderHook, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { useCheckoutReturn } from '../useCheckoutReturn.js';

afterEach(() => {
  vi.restoreAllMocks();
  window.history.replaceState(null, '', '/');
});

describe('returning from the payment page to a reservation', () => {
  it('says when the city has the money but could not apply it', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => new Response(JSON.stringify(
      String(url).endsWith('/verify-session') ? { paid: true, credited: false } : { enabled: true },
    ), { status: 200, headers: { 'Content-Type': 'application/json' } }));
    window.history.replaceState(null, '', '/reserve?payment=success&session_id=cs_1');
    const { result } = renderHook(() => useCheckoutReturn());
    await waitFor(() => expect(result.current.payMsg.isError).toBe(true));
    expect(result.current.payMsg.text).toContain('could not be applied');
  });
});
