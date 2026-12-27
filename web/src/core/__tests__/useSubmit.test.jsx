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
import { act, fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import BusyButton from '../BusyButton.jsx';
import { useSubmit } from '../useSubmit.js';

it('sends a form once at a time, and again after an answer or an error', async () => {
  let answer;
  const send = vi.fn(() => new Promise((resolve) => { answer = resolve; }));
  function Form() {
    const [busy, onSubmit] = useSubmit(send);
    return <form aria-label="f" onSubmit={onSubmit}><BusyButton type="submit" busy={busy}>{busy ? 'Saving…' : 'Save'}</BusyButton></form>;
  }
  render(<Form />);
  expect(fireEvent.submit(screen.getByRole('form'))).toBe(false); // the page does not reload
  fireEvent.submit(screen.getByRole('form'));
  expect(screen.getByRole('button', { name: 'Saving…' })).toHaveAttribute('aria-disabled', 'true');
  expect(send).toHaveBeenCalledTimes(1);
  await act(async () => answer());
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  expect(send).toHaveBeenCalledTimes(2);
  await act(async () => answer());
  expect(screen.getByRole('button', { name: 'Save' })).not.toHaveAttribute('aria-disabled');
});
