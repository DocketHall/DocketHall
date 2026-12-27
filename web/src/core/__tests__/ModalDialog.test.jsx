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

import React, { useLayoutEffect, useState } from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import CloseDialogButton from '../CloseDialogButton.jsx';
import { ConfirmDialogHost, confirmAction } from '../ConfirmDialog.jsx';
import ModalDialog, { useDialog } from '../ModalDialog.jsx';
import ModalHeader from '../ModalHeader.jsx';
import { discardUnsavedChanges, hasUnsavedChanges, markSaved, watchUnsavedChanges } from '../unsavedChanges.js';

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

it('closes by the first press once the work has ended', () => {
  const onClose = vi.fn();
  // Presses Close as soon as the dialog is drawn, before anything React leaves for later.
  function Page({ busy }) {
    useLayoutEffect(() => { if (!busy) document.querySelector('[role="dialog"] button').click(); }, [busy]);
    return <ModalDialog ariaLabel="Sent" onClose={onClose} busy={busy}><CloseDialogButton>Close</CloseDialogButton></ModalDialog>;
  }
  const { rerender } = render(<Page busy />);
  rerender(<Page busy={false} />);
  expect(onClose).toHaveBeenCalledTimes(1);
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

describe('the second press of whoever clicks or presses Enter twice', () => {
  const opens = [
    ['a dialog', (closed) => render(<ModalDialog ariaLabel="D" onClose={closed}><button type="button" onClick={closed}>Do it</button></ModalDialog>)],
    ['a question', (closed) => {
      render(<ConfirmDialogHost />);
      act(() => { confirmAction({ title: 'Refund?', confirmLabel: 'Do it' }).then(closed); });
    }],
  ];
  afterEach(() => vi.useRealTimers());

  it.each(opens)('neither closes nor answers %s that the first one opened', async (_what, open) => {
    vi.useFakeTimers({ toFake: ['performance'] });
    const closed = vi.fn();
    open(closed);
    const backdrop = screen.getByRole('dialog');
    const button = screen.getByRole('button', { name: 'Do it' });
    const clickTwice = (el, detail) => {
      fireEvent.mouseDown(el, { detail });
      fireEvent.click(el, { detail });
    };
    clickTwice(backdrop, 2);
    clickTwice(button, 2);
    expect(fireEvent.keyDown(button, { key: 'Enter' })).toBe(false);
    await act(async () => {});
    expect(closed).not.toHaveBeenCalled();

    vi.advanceTimersByTime(600);
    expect(fireEvent.keyDown(button, { key: 'Enter' })).toBe(true);
    expect(fireEvent.keyDown(button, { key: 'Enter', repeat: true })).toBe(false);
    clickTwice(button, 2);
    await act(async () => {});
    expect(closed).toHaveBeenCalledTimes(1);
  });

  it('is meant when a field was filled in between, as a password manager does without any key', () => {
    render(<ModalDialog ariaLabel="D" onClose={() => {}}><input aria-label="Password" /></ModalDialog>);
    const field = screen.getByLabelText('Password');
    expect(fireEvent.keyDown(field, { key: 'Enter' })).toBe(false);
    fireEvent.input(field, { target: { value: 'secret' } });
    expect(fireEvent.keyDown(field, { key: 'Enter' })).toBe(true);
  });

  it('is meant when another key came in between, such as Tab', () => {
    render(<ModalDialog ariaLabel="D" onClose={() => {}}><button type="button">Do it</button></ModalDialog>);
    const button = screen.getByRole('button', { name: 'Do it' });
    expect(fireEvent.keyDown(button, { key: 'Enter' })).toBe(false);
    fireEvent.keyDown(button, { key: 'Tab' });
    expect(fireEvent.keyDown(button, { key: 'Enter' })).toBe(true);
  });

  it('is a press like any other when it is a single one, and writes a new line in a long box', () => {
    const closed = vi.fn();
    render(<ModalDialog ariaLabel="D" onClose={closed}><textarea aria-label="Notes" /></ModalDialog>);
    expect(fireEvent.keyDown(screen.getByLabelText('Notes'), { key: 'Enter' })).toBe(true);
    const backdrop = screen.getByRole('dialog');
    fireEvent.mouseDown(backdrop, { detail: 1 });
    fireEvent.click(backdrop, { detail: 1 });
    expect(closed).toHaveBeenCalledTimes(1);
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

  it('keep the focus in the dialog when they are kept', async () => {
    show();
    type('Notes', 'New');
    const backdrop = screen.getByRole('dialog', { name: 'Edit case' });
    expect(fireEvent.mouseDown(backdrop)).toBe(false); // a press that is let through puts the focus nowhere
    screen.getByLabelText('Notes').blur();
    fireEvent.keyDown(document, { key: 'Escape' });
    await answer('Keep editing');
    expect(backdrop).toContainElement(document.activeElement);
  });

  it('close the dialog when they are discarded by going back', () => {
    const { onClose } = show();
    type('Notes', 'New');
    discardUnsavedChanges();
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
