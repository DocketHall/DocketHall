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
import CloseDialogButton from '../CloseDialogButton.jsx';
import { ConfirmDialogHost, confirmAction } from '../ConfirmDialog.jsx';
import ModalDialog, { useDialog } from '../ModalDialog.jsx';
import ModalHeader from '../ModalHeader.jsx';
import { hasUnsavedChanges, markSaved, watchUnsavedChanges } from '../unsavedChanges.js';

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

describe('changes that are not saved', () => {
  function Leave({ go }) {
    const { leave } = useDialog();
    return <button type="button" onClick={() => leave(go)}>Another record</button>;
  }

  function show(props = {}) {
    const onClose = vi.fn();
    const go = vi.fn();
    render(
      <>
        <ConfirmDialogHost />
        <main><form><input aria-label="Page field" defaultValue="" /><button type="button">Save page</button></form></main>
        <ModalDialog ariaLabelledBy="t" onClose={onClose} {...props}>
          <ModalHeader id="t">Edit case</ModalHeader>
          <input aria-label="Search people" />
          <select aria-label="Priority" defaultValue="low"><option>low</option><option>high</option></select>
          <textarea aria-label="Notes" defaultValue="Old" />
          <button type="button">Save case</button>
          <Leave go={go} />
          <CloseDialogButton />
        </ModalDialog>
      </>,
    );
    return { onClose, go };
  }
  const type = (label, value) => {
    const el = screen.getByLabelText(label);
    el.focus();
    fireEvent.change(el, { target: { value } });
  };
  const click = (name) => fireEvent.click(screen.getByRole('button', { name }));
  const answer = async (name) => {
    fireEvent.click(await screen.findByRole('button', { name }));
    await waitFor(() => expect(screen.queryByText('Discard your changes?')).toBeNull());
  };

  it.each([
    ['Escape', () => fireEvent.keyDown(document, { key: 'Escape' })],
    ['the close button', () => click('Close dialog')],
    ['Cancel', () => click('Cancel')],
    ['a click outside', () => {
      const backdrop = screen.getByRole('dialog', { name: 'Edit case' });
      fireEvent.mouseDown(backdrop);
      fireEvent.click(backdrop);
    }],
  ])('are asked about on %s', async (_how, close) => {
    const { onClose } = show();
    type('Notes', 'New');
    close();
    await answer('Keep editing');
    expect(onClose).not.toHaveBeenCalled();
    expect(screen.getByLabelText('Notes')).toHaveValue('New');
    close();
    await answer('Discard changes');
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(hasUnsavedChanges()).toBe(false);
  });

  it('are asked about when something else takes the place of the fields', async () => {
    const { go } = show();
    type('Priority', 'high');
    click('Another record');
    await answer('Keep editing');
    expect(go).not.toHaveBeenCalled();
    click('Another record');
    await answer('Discard changes');
    expect(go).toHaveBeenCalledTimes(1);
  });

  it('are none after a search, or when the old text is back', () => {
    const { onClose } = show();
    type('Search people', 'lee');
    type('Notes', 'New');
    type('Notes', 'Old');
    type('Page field', 'typed behind the dialog');
    click('Cancel');
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('can be made with buttons', async () => {
    const { onClose } = show({ unsaved: true });
    expect(hasUnsavedChanges()).toBe(true);
    click('Cancel');
    await answer('Keep editing');
    expect(onClose).not.toHaveBeenCalled();
  });

  it('are gone once saved, and those of the page stay', () => {
    const stop = watchUnsavedChanges();
    const { onClose } = show();
    type('Page field', 'typed');
    type('Notes', 'New');
    click('Save case');
    markSaved();
    click('Cancel');
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(hasUnsavedChanges()).toBe(true);
    click('Save page');
    markSaved();
    expect(hasUnsavedChanges()).toBe(false);
    stop();
  });

  it('are still watched on the page after the dialog has gone', () => {
    const stop = watchUnsavedChanges();
    const { rerender } = render(<main><textarea aria-label="Memo" /></main>);
    const memo = <main><textarea aria-label="Memo" /></main>;
    rerender(<>{memo}<ModalDialog ariaLabel="D" onClose={() => {}} /></>);
    rerender(<>{memo}</>);
    type('Memo', 'x');
    expect(hasUnsavedChanges()).toBe(true);
    stop();
  });

  it('cannot be lost while they are being saved', () => {
    const { onClose, go } = show({ busy: true });
    fireEvent.keyDown(document, { key: 'Escape' });
    click('Close dialog');
    click('Cancel');
    click('Another record');
    expect(onClose).not.toHaveBeenCalled();
    expect(go).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Cancel' })).toHaveAttribute('aria-disabled', 'true');
  });

  it('do not include the answer to a question', async () => {
    render(<ConfirmDialogHost />);
    const said = confirmAction({ title: 'Delete?', confirmLabel: 'Delete', promptLabel: 'Reason' });
    await screen.findByLabelText('Reason');
    type('Reason', 'because');
    fireEvent.keyDown(document, { key: 'Escape' });
    await expect(said).resolves.toBeNull();
  });

  it('has no close button when it cannot be closed', () => {
    show({ onClose: undefined });
    expect(screen.queryByRole('button', { name: 'Close dialog' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Cancel' })).toBeNull();
  });
});
