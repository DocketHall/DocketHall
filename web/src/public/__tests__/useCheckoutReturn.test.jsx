/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { renderHook, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { startCheckout } from '../startCheckout.js';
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

  it.each([
    ['still on its way', { paid: false }, 'Your payment is still being processed. Check the status again in a few minutes.'],
    ['in, for something without a number', { paid: true }, 'Payment received! Thank you.'],
  ])('says that the money is %s', async (_, verified, text) => {
    answering(verified);
    window.history.replaceState(null, '', '/reserve?payment=success&session_id=cs_1');
    const { result } = renderHook(() => useCheckoutReturn());
    await waitFor(() => expect(result.current.payMsg).toEqual({ text, isError: false }));
    await waitFor(() => expect(result.current.paymentChecks).toBe(1));
    expect(window.location.search).toBe('');
  });

  it('asks nobody to pay twice when the payment cannot be checked, and keeps the address for another look', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('offline'));
    window.history.replaceState(null, '', '/reserve?payment=success&session_id=cs_1');
    const { result } = renderHook(() => useCheckoutReturn());
    await waitFor(() => expect(result.current.payMsg).toEqual({ text: expect.stringContaining('before paying a second time'), isError: true }));
    expect(window.location.search).toBe('?payment=success&session_id=cs_1');
  });
});

describe('going to the payment page', () => {
  const leaving = async (checkout_url) => {
    const page = { origin: window.location.origin, href: '' };
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(Response.json({ checkout_url }));
    vi.stubGlobal('location', page);
    try {
      await startCheckout('bill', 3, 'UTIL-3');
      return page.href;
    } finally {
      vi.unstubAllGlobals();
    }
  };

  it('names the one thing that is paid', async () => {
    expect(await leaving('https://pay.example.com/c/1')).toBe('https://pay.example.com/c/1');
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ item_type: 'bill', item_id: 3, reference_number: 'UTIL-3' });
  });

  it.each(['javascript:alert(1)', ''])('goes nowhere when the address is "%s"', async (address) => {
    await expect(leaving(address)).rejects.toThrow('Could not start checkout');
  });
});
