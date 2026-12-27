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
import SelectThenApply from '../SelectThenApply.jsx';
import { KEEP_DRAFT } from '../useRowDraft.js';

const show = (onApply, value = 'clerk') => (
  <SelectThenApply label="User type" action="Change" value={value} onApply={onApply}>
    <option value="clerk">Clerk</option>
    <option value="council">Council</option>
    <option value="mayor">Mayor</option>
  </SelectThenApply>
);

describe('SelectThenApply', () => {
  it('does nothing until its button is pressed, then puts the focus back on the menu', async () => {
    const onApply = vi.fn().mockResolvedValue(undefined);
    render(show(onApply));
    const menu = screen.getByRole('combobox', { name: 'User type' });
    expect(screen.queryByRole('button')).toBeNull();

    fireEvent.change(menu, { target: { value: 'council' } });
    expect(onApply).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: 'Change: User type' }));
    expect(onApply).toHaveBeenCalledWith('council', menu);
    await waitFor(() => expect(document.activeElement).toBe(menu));
    await waitFor(() => expect(screen.queryByRole('button')).toBeNull());
  });

  it('follows a value that was changed somewhere else', () => {
    const { rerender } = render(show(vi.fn()));
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'mayor' } }); // not applied yet
    rerender(show(vi.fn(), 'council'));
    expect(screen.getByRole('combobox').value).toBe('council');
    expect(screen.queryByRole('button')).toBeNull();
  });

  const pick = (value) => fireEvent.change(screen.getByRole('combobox'), { target: { value } });
  const press = () => fireEvent.click(screen.getByRole('button', { name: 'Change: User type' }));

  it('shows the saved value again after it was called off, and what was chosen when it is kept', async () => {
    const onApply = vi.fn().mockResolvedValueOnce(KEEP_DRAFT).mockResolvedValueOnce(undefined);
    render(show(onApply));
    pick('council');
    press();
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('combobox')));
    expect(screen.getByRole('combobox').value).toBe('council');
    press();
    await waitFor(() => expect(screen.getByRole('combobox').value).toBe('clerk'));
    expect(onApply).toHaveBeenCalledTimes(2);
  });

  it('keeps what was chosen while an earlier choice was being saved', async () => {
    let finish;
    const onApply = vi.fn(() => new Promise((resolve) => { finish = resolve; }));
    const { rerender } = render(show(onApply));
    pick('council');
    press();
    pick('mayor');
    rerender(show(onApply, 'council')); // the first one is saved
    await act(async () => finish());
    expect(screen.getByRole('combobox').value).toBe('mayor');
    press();
    expect(onApply).toHaveBeenLastCalledWith('mayor', screen.getByRole('combobox'));
  });
});
