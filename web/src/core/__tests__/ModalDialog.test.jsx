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
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import ModalDialog from '../ModalDialog.jsx';

describe('ModalDialog', () => {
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
});

describe('forms and backdrop', () => {
  it('does not submit the page form around it', () => {
    const outer = vi.fn((e) => e.preventDefault());
    const inner = vi.fn((e) => e.preventDefault());
    render(
      <form onSubmit={outer}>
        <ModalDialog ariaLabel="Inner" onClose={() => {}}>
          <form onSubmit={inner}><button type="submit">Insert</button></form>
        </ModalDialog>
      </form>,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Insert' }));
    expect(inner).toHaveBeenCalledTimes(1);
    expect(outer).not.toHaveBeenCalled();
  });

  it('ignores a drag that ends on the backdrop', () => {
    const onClose = vi.fn();
    render(<ModalDialog ariaLabel="D" onClose={onClose}><input aria-label="Name" /></ModalDialog>);
    const backdrop = screen.getByRole('dialog');
    fireEvent.mouseDown(screen.getByLabelText('Name'));
    fireEvent.click(backdrop);
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.mouseDown(backdrop);
    fireEvent.click(backdrop);
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
