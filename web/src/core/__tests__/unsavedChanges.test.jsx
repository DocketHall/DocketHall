/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ConfirmDialogHost } from '../ConfirmDialog.jsx';
import CreatePanel from '../CreatePanel.jsx';
import { guardNavigation, hasUnsavedChanges, markSaved, watchUnsavedChanges } from '../unsavedChanges.js';

let stop;
beforeEach(() => { stop = watchUnsavedChanges(); });
afterEach(() => stop());

function type(label, value) {
  const el = screen.getByLabelText(label);
  fireEvent.focusIn(el);
  fireEvent.change(el, { target: { value } });
}

const page = (
  <>
    <ConfirmDialogHost />
    <main>
      <input aria-label="Search permits" />
      <form onSubmit={(e) => e.preventDefault()}>
        <input aria-label="Title" defaultValue="Old" />
        <button type="submit">Save</button>
      </form>
    </main>
  </>
);

describe('unsaved changes', () => {
  it('ignores search boxes and text put back as it was', () => {
    render(page);
    type('Search permits', 'fence');
    expect(hasUnsavedChanges()).toBe(false);
    type('Title', 'New');
    expect(hasUnsavedChanges()).toBe(true);
    type('Title', 'Old');
    expect(hasUnsavedChanges()).toBe(false);
  });

  it('asks before leaving, and only leaves when told to', async () => {
    render(page);
    type('Title', 'New');
    const go = vi.fn();
    guardNavigation(go);
    fireEvent.click(await screen.findByRole('button', { name: 'Keep editing' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(go).not.toHaveBeenCalled();
    guardNavigation(go);
    fireEvent.click(await screen.findByRole('button', { name: 'Discard changes' }));
    await waitFor(() => expect(go).toHaveBeenCalledTimes(1));
    expect(hasUnsavedChanges()).toBe(false);
  });

  it('stops asking once the form is saved', () => {
    render(page);
    type('Title', 'New');
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    markSaved();
    const go = vi.fn();
    guardNavigation(go);
    expect(go).toHaveBeenCalledTimes(1);
  });
});

describe('CreatePanel', () => {
  it('starts closed, keeps typed text, and closes when a row is added', () => {
    const panel = (n) => <CreatePanel label="+ Add Page" savedCount={n}><input aria-label="Page title" /></CreatePanel>;
    const { rerender } = render(panel(2));
    expect(screen.getByLabelText('Page title')).not.toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: '+ Add Page' }));
    expect(screen.getByLabelText('Page title')).toHaveFocus();
    fireEvent.change(screen.getByLabelText('Page title'), { target: { value: 'Trash days' } });
    fireEvent.click(screen.getByRole('button', { name: 'Close Form' }));
    fireEvent.click(screen.getByRole('button', { name: '+ Add Page' }));
    expect(screen.getByLabelText('Page title')).toHaveValue('Trash days');
    rerender(panel(3));
    expect(screen.getByLabelText('Page title')).not.toBeVisible();
  });
});
