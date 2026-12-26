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

describe('coming back from the payment page', () => {
  const answering = (verified) => vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => new Response(JSON.stringify(
    String(url).endsWith('/verify-session') ? verified : { enabled: true },
  ), { status: 200, headers: { 'Content-Type': 'application/json' } }));

  it('says what was paid', async () => {
    answering({ paid: true, credited: true, reference: 'RES-7' });
    window.history.replaceState(null, '', '/reserve?payment=success&session_id=cs_1');
    const { result } = renderHook(() => useCheckoutReturn());
    await waitFor(() => expect(result.current.payMsg.text).toBe('Payment received for RES-7. Thank you.'));
  });

  it('says that nothing was charged when the payer left', async () => {
    answering({});
    window.history.replaceState(null, '', '/reserve?payment=cancelled');
    const { result } = renderHook(() => useCheckoutReturn());
    await waitFor(() => expect(result.current.payMsg.text).toContain('nothing was charged'));
    expect(window.location.search).toBe('');
  });
});
