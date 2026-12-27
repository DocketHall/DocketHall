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
import RowTextBox from '../RowTextBox.jsx';
import { KEEP_DRAFT, useRowDraft } from '../useRowDraft.js';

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
  expect(onSave.mock.calls).toEqual([['new', 'old']]);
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

/** A save that ends when the test says so. */
function slowSave() {
  let done;
  const save = vi.fn(() => new Promise((resolve) => { done = resolve; }));
  return { save, finish: () => act(async () => done()) };
}

it('keeps what was typed while an earlier text was being saved', async () => {
  const { save, finish } = slowSave();
  const { rerender } = render(show('old', save));
  leaveWith('new');
  fireEvent.change(box(), { target: { value: 'new and more' } });
  rerender(show('new', save)); // the save loads the list again before it ends
  expect(box()).toHaveValue('new and more');
  await finish();
  expect(box()).toHaveValue('new and more');
  fireEvent.blur(box());
  expect(save).toHaveBeenLastCalledWith('new and more', 'new'); // not 'old': this person replaced that one
});

it('keeps what is being typed when somebody else saves the same row', () => {
  const { rerender } = render(show('old', vi.fn()));
  fireEvent.change(box(), { target: { value: 'mine' } });
  const save = vi.fn();
  rerender(show('theirs', save));
  expect(box()).toHaveValue('mine');
  leaveWith('mine too');
  expect(save).toHaveBeenCalledWith('mine too', 'old'); // so the server can tell that 'theirs' was not seen
});

function Choice({ row, save }) {
  const choice = useRowDraft(row.status, row);
  return (
    <>
      <input aria-label="Status" value={choice.value} onChange={(e) => choice.set(e.target.value)} />
      {choice.changed && <button type="button" onClick={() => choice.commit(save)}>Save</button>}
    </>
  );
}

describe('a choice that belongs to a loaded row', () => {
  const status = () => screen.getByLabelText('Status');
  const choose = (value) => fireEvent.change(status(), { target: { value } });

  it('is forgotten when the list is loaded again, even with the same value', () => {
    const { rerender } = render(<Choice row={{ status: 'a' }} />);
    choose('b');
    rerender(<Choice row={{ status: 'a' }} />);
    expect(status()).toHaveValue('a');
  });

  it('is kept once when it was made while an earlier one was being saved', async () => {
    const { save, finish } = slowSave();
    const { rerender } = render(<Choice row={{ status: 'a' }} save={save} />);
    choose('b');
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    choose('c');
    rerender(<Choice row={{ status: 'b' }} save={save} />);
    await finish();
    expect(status()).toHaveValue('c');
    rerender(<Choice row={{ status: 'b' }} save={save} />);
    expect(status()).toHaveValue('b');
  });
});
