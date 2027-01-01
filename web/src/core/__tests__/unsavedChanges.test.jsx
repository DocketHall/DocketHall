/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ConfirmDialogHost } from '../ConfirmDialog.jsx';
import Form from '../Form.jsx';
import { useAppForm } from '../form.js';
import { discardUnsavedChanges, guardNavigation, hasUnsavedChanges, useUnsavedChanges, watchTabClosing } from '../unsavedChanges.js';

const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

function TitleForm({ name = 'Title', saved = 'Old', send = async () => {} }) {
  const form = useAppForm({ values: { title: saved }, send });
  return (
    <Form of={form}>
      <input aria-label={name} {...form.register('title')} />
      <button type="submit">Save {name}</button>
    </Form>
  );
}

describe('unsaved changes', () => {
  it('are none for a box outside every form, and for text put back as it was', () => {
    render(<><input aria-label="Search permits" /><TitleForm /></>);
    type('Search permits', 'fence');
    expect(hasUnsavedChanges()).toBe(false);
    type('Title', 'New');
    expect(hasUnsavedChanges()).toBe(true);
    type('Title', 'Old');
    expect(hasUnsavedChanges()).toBe(false);
  });

  it('are asked about before leaving, which happens only when told to', async () => {
    render(<><ConfirmDialogHost /><TitleForm /></>);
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

  it('stay in the other forms when one is saved', async () => {
    render(<><TitleForm name="One" /><TitleForm name="Two" /></>);
    type('One', 'a');
    type('Two', 'b');
    fireEvent.click(screen.getByRole('button', { name: 'Save One' }));
    await act(async () => {});
    expect(hasUnsavedChanges()).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Save Two' }));
    await waitFor(() => expect(hasUnsavedChanges()).toBe(false));
  });

  it('hold the tab open', () => {
    const stop = watchTabClosing();
    const close = () => !window.dispatchEvent(new Event('beforeunload', { cancelable: true }));
    render(<TitleForm />);
    expect(close()).toBe(false);
    type('Title', 'New');
    expect(close()).toBe(true);
    stop();
    expect(close()).toBe(false);
  });
});

describe('changes a screen declares', () => {
  function Screen({ dirty, ...options }) {
    useUnsavedChanges(dirty, options);
    return null;
  }

  it('asks about them only while there are any, and forgets a screen that has gone', () => {
    const { rerender, unmount } = render(<Screen dirty />);
    expect(hasUnsavedChanges()).toBe(true);
    rerender(<Screen dirty={false} />);
    expect(hasUnsavedChanges()).toBe(false);
    rerender(<Screen dirty={() => true} />);
    expect(hasUnsavedChanges()).toBe(true);
    unmount();
    expect(hasUnsavedChanges()).toBe(false);
  });

  it('does not ask about a draft that is kept at the address being opened', () => {
    render(<Screen dirty within="/app/users" />);
    expect(hasUnsavedChanges('/app/users/add?x=1')).toBe(false);
    expect(hasUnsavedChanges('/app/users-report')).toBe(true);
    expect(hasUnsavedChanges()).toBe(true);
  });

  it('puts the saved values back once, then asks again only about new changes', () => {
    const discard = vi.fn();
    const { rerender } = render(<Screen dirty discard={discard} />);
    discardUnsavedChanges();
    expect(discard).toHaveBeenCalledTimes(1);
    expect(hasUnsavedChanges()).toBe(false);
    rerender(<Screen dirty={false} discard={discard} />);
    rerender(<Screen dirty discard={discard} />);
    expect(hasUnsavedChanges()).toBe(true);
  });
});
