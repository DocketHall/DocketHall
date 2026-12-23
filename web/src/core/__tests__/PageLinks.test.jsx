/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import PageLinks from '../PageLinks.jsx';
import { ToastProvider } from '../toast.jsx';

describe('PageLinks', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('opens the page and copies its full address', async () => {
    const writeText = vi.fn(async () => {});
    vi.stubGlobal('navigator', { clipboard: { writeText } });
    render(<PageLinks path="/reserve/lockers" name="Lockers" />);
    expect(screen.getByRole('link', { name: /View page for Lockers/ })).toHaveAttribute('href', '/reserve/lockers');
    fireEvent.click(screen.getByRole('button', { name: 'Copy link for Lockers' }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/reserve/lockers`));
  });

  it('keeps the address on screen as an error when it cannot be copied', async () => {
    vi.stubGlobal('navigator', { clipboard: { writeText: vi.fn(async () => { throw new Error('denied'); }) } });
    render(<ToastProvider><PageLinks path="/reserve/lockers" name="Lockers" /></ToastProvider>);
    fireEvent.click(screen.getByRole('button', { name: 'Copy link for Lockers' }));
    const message = await screen.findByText(`Copy this link: ${window.location.origin}/reserve/lockers`);
    expect(message.closest('.toast')).toHaveClass('error');
  });
});
