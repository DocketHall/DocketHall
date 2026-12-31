/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useRef, useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useSession } from '../shell/useSession.js';
import { SessionBanners } from '../shell/ShellBanners.jsx';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const inMinutes = (minutes) => new Date(Date.now() + minutes * 60_000).toISOString();

function Warning({ showToast }) {
  const [sessionExpiresAt, setSessionExpiresAt] = useState(() => inMinutes(3));
  const mainRef = useRef(null);
  const session = useSession({ sessionExpiresAt, setSessionExpiresAt, mainRef, showToast });
  if (session.sessionWarnMinutes === null) return <main ref={mainRef} tabIndex={-1} />;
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
});
