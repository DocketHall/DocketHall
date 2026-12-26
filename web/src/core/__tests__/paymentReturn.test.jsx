import { renderHook } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import permits from '../../modules/permits/index.jsx';
import { useRouteHash } from '../shell/useRouteHash.js';

const opens = (route) => permits.routes.some((r) => r.match(route));

// The addresses card checkout sends a permit's payer back to (api/app/modules/permits/online_payments.py).
describe('returning from card checkout for a permit', () => {
  afterEach(() => window.history.replaceState(null, '', '/'));

  it.each([
    '/app?payment=success&session_id=cs_1#my-permits',
    '/app?payment=cancelled#my-permits',
    '/app/my-permits?payment=success&session_id=cs_1',
  ])('%s opens My Permits', (address) => {
    window.history.replaceState(null, '', address);
    const { result } = renderHook(() => useRouteHash());
    expect(result.current.hash).toBe('my-permits');
    expect(opens(result.current.hash)).toBe(true);
    // The payment is still confirmed from the address, so what checkout added stays there.
    expect(window.location.search).toBe(address.slice(address.indexOf('?')).split('#')[0]);
  });
});
