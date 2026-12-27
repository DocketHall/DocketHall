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

import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { confirmAction, useConfirmDialog } from '../ConfirmDialog.jsx';
import { ToastProvider } from '../toast.jsx';

function ConfirmHarness({ onResult, promptRequired, confirmLabel = 'Save Template' }) {
  const { askConfirm, confirmDialog } = useConfirmDialog();
  return (
    <div>
      <button
        type="button"
        onClick={async () => {
          const val = await askConfirm({
            title: 'Save as Template',
            promptLabel: 'Template name',
            promptDefault: 'Council Template',
            promptRequired,
            confirmLabel,
          });
          onResult(val);
        }}
      >
        Open Prompt
      </button>
      {confirmDialog}
    </div>
  );
}

describe('ConfirmDialog', () => {
  it('useConfirmDialog renders accessible prompt modal and resolves submitted value', async () => {
    const onResult = vi.fn();
    render(<ConfirmHarness onResult={onResult} />);

    fireEvent.click(screen.getByRole('button', { name: 'Open Prompt' }));
    expect(screen.getByRole('dialog', { name: 'Save as Template' })).toBeInTheDocument();

    const input = screen.getByLabelText('Template name');
    fireEvent.change(input, { target: { value: 'Regular Meeting Template' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Template' }));

    await waitFor(() => {
      expect(onResult).toHaveBeenCalledWith('Regular Meeting Template');
    });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it.each([['Cancel Inspection', 'Go Back'], ['Delete Inspection', 'Cancel']])('beside "%s", the button that changes nothing is "%s"', async (confirmLabel, stay) => {
    const onResult = vi.fn();
    render(<ConfirmHarness onResult={onResult} confirmLabel={confirmLabel} />);
    fireEvent.click(screen.getByRole('button', { name: 'Open Prompt' }));
    fireEvent.click(screen.getByRole('button', { name: stay }));
    await waitFor(() => expect(onResult).toHaveBeenCalledWith(null));
  });

  it('keeps a prompt that needs an answer open while it is blank', () => {
    const onResult = vi.fn();
    render(<ConfirmHarness onResult={onResult} promptRequired />);
    fireEvent.click(screen.getByRole('button', { name: 'Open Prompt' }));
    const input = screen.getByLabelText(/^Template name/);
    for (const blank of ['', '   ']) {
      fireEvent.change(input, { target: { value: blank } });
      expect(input).toBeInvalid();
      fireEvent.click(screen.getByRole('button', { name: 'Save Template' }));
      expect(screen.getByRole('dialog')).toBeInTheDocument();
    }
    fireEvent.change(input, { target: { value: ' Weekly ' } });
    expect(input).toBeValid();
    expect(onResult).not.toHaveBeenCalled();
  });

  it('confirmAction renders accessible modal via ConfirmDialogHost inside ToastProvider', async () => {
    render(
      <ToastProvider>
        <div>App content</div>
      </ToastProvider>,
    );
    let pending;
    act(() => {
      pending = confirmAction({ title: 'Delete item "Test"?', message: 'This cannot be undone.', confirmLabel: 'Delete', danger: true });
    });
    const dialog = await screen.findByRole('dialog', { name: 'Delete item "Test"?' });
    expect(dialog).toHaveTextContent('This cannot be undone.');
    expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument();
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    // The first control gets the focus, and VoiceOver reads only what describes that.
    expect(screen.getByRole('button', { name: 'Cancel' })).toHaveAccessibleDescription('This cannot be undone.');
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await expect(pending).resolves.toBe(false);
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });
  });

  it('gives what was typed, or null when a prompt is cancelled', async () => {
    render(<ToastProvider><div /></ToastProvider>);
    for (const [button, given] of [['Cancel', null], ['Return It', 'Page 2 is missing']]) {
      let pending;
      act(() => { pending = confirmAction({ title: 'Return the plan?', message: 'The applicant is emailed.', confirmLabel: 'Return It', promptLabel: 'What to change' }); });
      fireEvent.change(await screen.findByLabelText('What to change'), { target: { value: 'Page 2 is missing' } });
      fireEvent.click(screen.getByRole('button', { name: button }));
      await expect(pending).resolves.toBe(given);
    }
  });
});
