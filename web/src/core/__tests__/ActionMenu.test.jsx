/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import ActionMenu from '../ActionMenu.jsx';
import { pressEscape } from '../../test/rowMenu.js';

const opener = () => screen.getByRole('button', { name: 'More actions' });

function open(items) {
  render(<ActionMenu items={items} />);
  fireEvent.click(opener());
}

describe('ActionMenu', () => {
  it('shows nothing when every item is hidden', () => {
    const { container } = render(<ActionMenu items={[null, { label: 'Delete', hidden: true }]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it('runs the chosen item, closes, and returns focus to its button', () => {
    const onClick = vi.fn();
    open([{ label: 'Edit', onClick }]);
    fireEvent.click(screen.getByRole('menuitem', { name: 'Edit' }));
    expect(onClick).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
    expect(opener()).toHaveFocus();
  });

  it('opens when the press ends, so that whoever slides off the button has changed nothing', () => {
    render(<ActionMenu items={[{ label: 'Edit' }]} />);
    const mouse = { button: 0, pointerType: 'mouse', pointerId: 1 };
    fireEvent.pointerDown(opener(), mouse);
    fireEvent.mouseDown(opener(), mouse);
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
    expect(opener()).toHaveAttribute('aria-expanded', 'false');
    fireEvent.pointerUp(opener(), mouse);
    fireEvent.mouseUp(opener(), mouse);
    fireEvent.click(opener(), { ...mouse, detail: 1 });
    expect(screen.getByRole('menu', { name: 'More actions' })).toBeInTheDocument();
  });

  it.each([['ArrowDown', 'Edit'], ['ArrowUp', 'Delete']])('opens with %s, at the item on that side', async (key, name) => {
    render(<ActionMenu items={[{ label: 'Edit' }, { label: 'Delete' }]} />);
    act(() => opener().focus());
    fireEvent.keyDown(opener(), { key });
    await waitFor(() => expect(screen.getByRole('menuitem', { name })).toHaveFocus());
  });

  it('moves between the items that can be used with the arrow keys', async () => {
    open([{ label: 'Edit' }, { label: 'Publish', disabled: true }, { label: 'Delete' }]);
    const edit = screen.getByRole('menuitem', { name: 'Edit' });
    const remove = screen.getByRole('menuitem', { name: 'Delete' });
    act(() => edit.focus());
    fireEvent.keyDown(edit, { key: 'ArrowDown' });
    expect(remove).toHaveFocus();
    fireEvent.keyDown(remove, { key: 'ArrowDown' });
    expect(edit).toHaveFocus();
    fireEvent.keyDown(edit, { key: 'ArrowUp' });
    expect(remove).toHaveFocus();
    fireEvent.keyDown(remove, { key: 'Home' });
    expect(edit).toHaveFocus();
    fireEvent.keyDown(edit, { key: 'End' });
    expect(remove).toHaveFocus();
  });

  it('closes on Escape and on a press outside it', async () => {
    open([{ label: 'Edit' }]);
    pressEscape();
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
    await waitFor(() => expect(opener()).toHaveFocus());
    fireEvent.click(opener());
    fireEvent.pointerDown(document.body);
    fireEvent.click(document.body);
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
  });
});
