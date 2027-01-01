/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useRef, useState } from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useSession } from '../shell/useSession.js';
import { SessionBanners } from '../shell/ShellBanners.jsx';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const inMinutes = (minutes) => new Date(Date.now() + minutes * 60_000).toISOString();

function Warning({ showToast, endsIn = 3 }) {
  const [sessionExpiresAt, setSessionExpiresAt] = useState(() => inMinutes(endsIn));
  const mainRef = useRef(null);
  const session = useSession({ sessionExpiresAt, setSessionExpiresAt, mainRef, showToast });
  if (session.sessionWarnMinutes === null && !session.sessionExpired) return <main ref={mainRef} tabIndex={-1} />;
  return <><SessionBanners headerHeight={0} {...session} /><main ref={mainRef} tabIndex={-1} /></>;
}

describe('returning from the payment page', () => {
  it('says when the city has the money but could not apply it', async () => {
    window.history.replaceState(null, '', '/app?payment=success&session_id=cs_1');
    mockApi.mockResolvedValue({ paid: true, credited: false });
    const showToast = vi.fn();
    render(<Warning showToast={showToast} />);
    await vi.waitFor(() => expect(showToast).toHaveBeenCalledWith(expect.stringContaining('could not be applied'), 'error'));
    window.history.replaceState(null, '', '/');
  });

  it.each([
    ['received', { paid: true, credited: true }, 'Payment received. Thank you!', 'ok'],
    ['still on its way', { paid: false }, /still processing/, 'warning'],
  ])('says that the payment is %s', async (_, answer, text, tone) => {
    window.history.replaceState(null, '', '/app?payment=success&session_id=cs_1');
    mockApi.mockReset().mockResolvedValue(answer);
    const showToast = vi.fn();
    render(<Warning showToast={showToast} />);
    await vi.waitFor(() => expect(showToast.mock.calls).toEqual([[expect.stringMatching(text), tone]]));
    expect(mockApi.mock.calls).toEqual([['/api/payments/verify-session', { method: 'POST', body: JSON.stringify({ session_id: 'cs_1' }) }]]);
    window.history.replaceState(null, '', '/');
  });

  it('asks nobody to pay twice when the payment cannot be checked', async () => {
    window.history.replaceState(null, '', '/app?payment=success&session_id=cs_1');
    mockApi.mockReset().mockRejectedValue(new Error('offline'));
    const showToast = vi.fn();
    render(<Warning showToast={showToast} />);
    await vi.waitFor(() => expect(showToast).toHaveBeenCalledWith(expect.stringContaining('please do not pay again'), 'error'));
    window.history.replaceState(null, '', '/');
  });

  it.each(['?payment=cancelled&session_id=cs_1', '?payment=success', ''])('checks no payment at /app%s', (search) => {
    window.history.replaceState(null, '', `/app${search}`);
    mockApi.mockReset();
    render(<Warning showToast={vi.fn()} />);
    expect(mockApi).not.toHaveBeenCalled();
    window.history.replaceState(null, '', '/');
  });
});

describe('the session warning', () => {
  it('goes away when more time is given', async () => {
    mockApi.mockResolvedValue({ session_expires_at: inMinutes(480) });
    const showToast = vi.fn();
    render(<Warning showToast={showToast} />);
    fireEvent.click(screen.getByRole('button', { name: 'Stay Signed In' }));
    await vi.waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
    expect(showToast).toHaveBeenCalledWith('Session extended.', 'ok');
  });

  it('says so when the session is at its maximum length', async () => {
    mockApi.mockResolvedValue({ session_expires_at: inMinutes(3) });
    const showToast = vi.fn();
    render(<Warning showToast={showToast} />);
    fireEvent.click(screen.getByRole('button', { name: 'Stay Signed In' }));
    await vi.waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('cannot be extended'));
    expect(screen.queryByRole('button', { name: 'Stay Signed In' })).toBeNull();
    expect(showToast).not.toHaveBeenCalled();
  });

  it.each([[4.9, 'about 5 minutes'], [0.5, 'about 1 minute']])('shows in the last five minutes: %s', (endsIn, text) => {
    render(<Warning showToast={vi.fn()} endsIn={endsIn} />);
    expect(screen.getByRole('alert')).toHaveTextContent(text);
  });

  it.each([5.5, 480, -1])('is not shown with %s minutes to go', (endsIn) => {
    render(<Warning showToast={vi.fn()} endsIn={endsIn} />);
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('comes by itself as the end draws near', () => {
    vi.useFakeTimers();
    try {
      render(<Warning showToast={vi.fn()} endsIn={6} />);
      expect(screen.queryByRole('alert')).toBeNull();
      act(() => vi.advanceTimersByTime(90_000));
      expect(screen.getByRole('alert')).toHaveTextContent('about 5 minutes');
    } finally {
      vi.useRealTimers();
    }
  });

  it('stays when no more time could be had, and says why', async () => {
    mockApi.mockReset().mockRejectedValue(new Error('The server is busy.'));
    const showToast = vi.fn();
    render(<Warning showToast={showToast} />);
    fireEvent.click(screen.getByRole('button', { name: 'Stay Signed In' }));
    await vi.waitFor(() => expect(showToast.mock.calls).toEqual([['The server is busy.', 'error']]));
    expect(screen.getByRole('button', { name: 'Stay Signed In' })).toBeInTheDocument();
  });

  it('says that the session has ended, with a way back to this page', () => {
    window.history.replaceState(null, '', '/app/permits?tab=mine');
    render(<Warning showToast={vi.fn()} endsIn={480} />);
    act(() => { window.dispatchEvent(new Event('dockethall:session-expired')); });
    expect(screen.getByRole('alert')).toHaveTextContent('Your session has ended.');
    expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/?next=%2Fapp%2Fpermits%3Ftab%3Dmine');
    window.history.replaceState(null, '', '/');
  });
});
