import { renderHook } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import permits from '../../modules/permits/index.jsx';
import { resolveRoute } from '../shell/resolveRoute.js';
import { useWorkspacePath } from '../shell/routes.js';

const opens = (path) => resolveRoute(path, permits.routes, { id: 1, role: 'member', permissions: ['permits.submit'] })?.activeSection;

// The addresses card checkout sends a permit's payer back to (api/app/modules/permits/fees/online_payments.py).
describe('returning from card checkout for a permit', () => {
  afterEach(() => window.history.replaceState(null, '', '/'));

  it.each([
    '/app?payment=success&session_id=cs_1#my-permits',
    '/app?payment=cancelled#my-permits',
    '/app/my-permits?payment=success&session_id=cs_1',
  ])('%s opens My Permits', (address) => {
    window.history.replaceState(null, '', address);
    const { result } = renderHook(() => useWorkspacePath());
    expect(result.current).toBe('my-permits');
    expect(opens(result.current)).toBe('my-permits');
    expect(window.location.pathname).toBe('/app/my-permits');
    // The payment is still confirmed from the address, so what checkout added stays there.
    expect(window.location.search).toBe(address.slice(address.indexOf('?')).split('#')[0]);
  });
});
