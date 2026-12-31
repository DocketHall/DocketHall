/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { stubFetch } from '../../test/fetch.js';
import { ConfirmDialogHost } from '../ConfirmDialog.jsx';
import { publicFetch } from '../publicFetch.js';
import { discardUnsavedChanges, guardNavigation, hasUnsavedChanges, markSaved, useUnsavedChanges, useUnsavedWarning, watchUnsavedChanges } from '../unsavedChanges.js';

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

  it('leaves the edits of other forms alone when one form is saved', () => {
    render(<main>{['One', 'Two'].map((name) => (
      <form key={name} onSubmit={(e) => e.preventDefault()}><input aria-label={name} /><button type="submit">Save {name}</button></form>
    ))}</main>);
    type('One', 'a');
    type('Two', 'b');
    fireEvent.click(screen.getByRole('button', { name: 'Save One' }));
    markSaved();
    expect(hasUnsavedChanges()).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Save Two' }));
    markSaved();
    expect(hasUnsavedChanges()).toBe(false);
  });

  it('ignores a search box that only its label names, and text the browser filled in', () => {
    render(<main>
      <label htmlFor="s">Search people</label><input id="s" />
      <form><input aria-label="Key" type="password" /></form>
    </main>);
    type('Search people', 'lee');
    fireEvent.input(screen.getByLabelText('Key'), { target: { value: 'saved password' } });
    expect(hasUnsavedChanges()).toBe(false);
  });

  it('counts a value from the moment the field is entered, not from an earlier record', () => {
    const { rerender } = render(<main><form><input aria-label="Title" value="First" onChange={() => {}} /></form></main>);
    fireEvent.focusIn(screen.getByLabelText('Title'));
    rerender(<main><form><input aria-label="Title" value="Second" onChange={() => {}} /></form></main>);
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

it('asks nothing on the public site once the form was sent', async () => {
  stubFetch({ '/api/docs/feedback': {} });
  const Site = () => { useUnsavedWarning(); return page; };
  render(<Site />);
  type('Title', 'New');
  expect(hasUnsavedChanges()).toBe(true);
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await publicFetch('/api/docs/feedback', { body: {} });
  expect(hasUnsavedChanges()).toBe(false);
  vi.unstubAllGlobals();
});
