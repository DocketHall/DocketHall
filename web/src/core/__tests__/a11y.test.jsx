/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import React, { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import ModalDialog from '../ModalDialog.jsx';
import PublicAiAssistant from '../PublicAiAssistant.jsx';
import { GlobalSearchBar } from '../../public/PublicHomeWidgets.jsx';

function ModalHarness() {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button type="button" onClick={() => setOpen(true)}>Open Modal</button>
      {open && (
        <ModalDialog ariaLabelledBy="harness-title" onClose={() => setOpen(false)}>
          <h2 id="harness-title">Test Dialog</h2>
          <button type="button">First Action</button>
          <button type="button" onClick={() => setOpen(false)}>Close</button>
        </ModalDialog>
      )}
    </div>
  );
}

describe('Accessibility helpers and widgets', () => {
  it('ModalDialog closes on Escape and restores focus to trigger', async () => {
    render(<ModalHarness />);
    const trigger = screen.getByRole('button', { name: 'Open Modal' });
    trigger.focus();
    fireEvent.click(trigger);

    const dialog = screen.getByRole('dialog', { name: 'Test Dialog' });
    expect(dialog).toBeInTheDocument();
    expect(dialog).toHaveAttribute('aria-modal', 'true');

    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });
    expect(document.activeElement).toBe(trigger);
  });

  it('PublicAiAssistant drawer exposes dialog role, labeled input, and Escape dismissal', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ enabled: true, configured: true }),
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<PublicAiAssistant activeTab="home" />);
    const launcher = await screen.findByTestId('public-ai-launcher');
    expect(launcher).toHaveAttribute('aria-haspopup', 'dialog');

    launcher.focus();
    fireEvent.click(launcher);

    const panel = await screen.findByTestId('public-ai-panel');
    expect(panel).toHaveAttribute('role', 'dialog');
    expect(panel).toHaveAttribute('aria-modal', 'true');
    expect(screen.getByLabelText('Ask a question about city services')).toBeInTheDocument();

    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => {
      expect(screen.queryByTestId('public-ai-panel')).not.toBeInTheDocument();
    });

    vi.unstubAllGlobals();
  });

  it('GlobalSearchBar keeps Search button enabled and announces short-query hint', () => {
    render(<GlobalSearchBar heroMode onSelectTab={() => {}} />);
    const searchBtn = screen.getByRole('button', { name: /Search/i });
    expect(searchBtn).not.toBeDisabled();

    fireEvent.click(searchBtn);
    expect(screen.getByRole('status')).toHaveTextContent(/at least 2 characters/i);
  });
});
