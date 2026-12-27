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
import { expect, it, vi } from 'vitest';
import RowTextBox from '../RowTextBox.jsx';
import { KEEP_DRAFT } from '../useRowDraft.js';

const box = () => screen.getByLabelText('Note');
const leaveWith = (value) => { fireEvent.change(box(), { target: { value } }); fireEvent.blur(box()); };
const show = (saved, onSave) => <RowTextBox aria-label="Note" saved={saved} onSave={onSave} />;

it('saves what was typed when the box is left, and nothing when it did not change', async () => {
  const onSave = vi.fn();
  render(show('old', onSave));
  fireEvent.blur(box());
  leaveWith('  old ');
  await waitFor(() => expect(box()).toHaveValue('old'));
  expect(onSave).not.toHaveBeenCalled();
  leaveWith(' new ');
  expect(onSave.mock.calls).toEqual([['new']]);
});

it('shows a value that somebody else saved', () => {
  const { rerender } = render(show('old', vi.fn()));
  rerender(show('theirs', vi.fn()));
  expect(box()).toHaveValue('theirs');
});

it('shows the saved value again after a refusal, but keeps text that is marked to be corrected', async () => {
  const onSave = vi.fn().mockResolvedValueOnce(null).mockResolvedValueOnce(KEEP_DRAFT);
  render(show('old', onSave));
  leaveWith('new');
  await waitFor(() => expect(box()).toHaveValue('old'));
  leaveWith('newer');
  await act(async () => {});
  expect(box()).toHaveValue('newer');
});

it('keeps the text on the screen until the save is done', async () => {
  let done;
  render(show('old', () => new Promise((resolve) => { done = resolve; })));
  leaveWith('new');
  await act(async () => {});
  expect(box()).toHaveValue('new');
  await act(async () => done());
  expect(box()).toHaveValue('old');
});
