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
import { expect, it, vi } from 'vitest';
import AddressPicker from '../AddressPicker.jsx';
import FormError from '../FormError.jsx';

const HOME = { id: 1, label: 'Home', line1: '12 Oak St', line2: 'Unit 2', city: 'Oakridge', state: 'MN', zip_code: '55000', connection: 'owner', is_mailing: false };
const CABIN = { ...HOME, id: 2, label: 'Lake cabin', line1: '4 Shore Rd', line2: '', is_mailing: true };
const HOME_TEXT = '12 Oak St, Unit 2, Oakridge, MN 55000';
const CABIN_TEXT = '4 Shore Rd, Oakridge, MN 55000';

function Form({ start = '', onText = () => {}, error = null, ...props }) {
  const [text, setText] = useState(start);
  onText(text);
  return (
    <form>
      <AddressPicker label="Property address" name="property_address" value={text} onChange={setText} {...props} />
      <FormError error={error} />
    </form>
  );
}
const question = () => screen.getByLabelText(/^Which address/);
const box = () => screen.queryByLabelText(/^Property address/);
const lastText = (onText) => onText.mock.calls.at(-1)[0];

it('is a plain box for somebody with no saved address', () => {
  render(<Form me={null} required />);
  expect(screen.queryByLabelText(/^Which address/)).toBeNull();
  expect(box()).toBeRequired();
});

it('fills in a single saved address, also when the account arrives late', () => {
  const onText = vi.fn();
  const { rerender } = render(<Form me={null} onText={onText} />);
  rerender(<Form me={{ addresses: [HOME] }} onText={onText} />);
  expect(question()).toHaveDisplayValue(`Home: ${HOME_TEXT}`);
  expect(lastText(onText)).toBe(HOME_TEXT);
  expect(box()).toBeNull();
});

it('only offers the address where a form does not want it filled in', () => {
  render(<Form me={{ addresses: [HOME] }} prefill={false} />);
  expect(question()).toHaveValue('');
  expect(screen.getByRole('option', { name: `Home: ${HOME_TEXT}` })).toBeInTheDocument();
});

it('asks which of several addresses a request is about', () => {
  const onText = vi.fn();
  render(<Form me={{ addresses: [HOME, CABIN] }} onText={onText} required />);
  expect(question()).toHaveValue('');
  expect(question()).toBeRequired();
  expect(lastText(onText)).toBe('');
  fireEvent.change(question(), { target: { value: '2' } });
  expect(lastText(onText)).toBe(CABIN_TEXT);
});

it('starts with the mailing address where mail is sent', () => {
  const onText = vi.fn();
  render(<Form me={{ addresses: [HOME, CABIN] }} use="mailing" onText={onText} />);
  expect(lastText(onText)).toBe(CABIN_TEXT);
});

it('always takes a different address, and keeps its box while it is typed', () => {
  const onText = vi.fn();
  render(<Form me={{ addresses: [HOME] }} onText={onText} />);
  fireEvent.change(question(), { target: { value: 'different' } });
  expect(lastText(onText)).toBe('');
  fireEvent.change(box(), { target: { value: HOME_TEXT } });
  expect(box()).toHaveValue(HOME_TEXT);
  fireEvent.change(box(), { target: { value: '9 Elm St' } });
  expect(lastText(onText)).toBe('9 Elm St');
});

it('does not fill the address in again after somebody clears it', () => {
  const onText = vi.fn();
  render(<Form me={{ addresses: [HOME] }} onText={onText} />);
  fireEvent.change(question(), { target: { value: '' } });
  expect(lastText(onText)).toBe('');
});

it('keeps what was typed before the account arrived', () => {
  const onText = vi.fn();
  const { rerender } = render(<Form me={null} onText={onText} />);
  fireEvent.change(box(), { target: { value: '9 Elm St' } });
  rerender(<Form me={{ addresses: [HOME] }} onText={onText} />);
  expect(box()).toHaveValue('9 Elm St');
});

it('shows an address restored from a draft as the saved one, or as a different one', () => {
  const { unmount } = render(<Form me={{ addresses: [HOME, CABIN] }} start={HOME_TEXT} />);
  expect(question()).toHaveValue('1');
  unmount();
  render(<Form me={{ addresses: [HOME, CABIN] }} start="9 Elm St" />);
  expect(box()).toHaveValue('9 Elm St');
});

it('marks the list or the box when the server refuses the address', async () => {
  const error = { message: 'Outside the city', detail: [{ loc: ['body', 'property_address'], msg: 'Outside the city' }] };
  const { rerender } = render(<Form me={{ addresses: [HOME] }} />);
  rerender(<Form me={{ addresses: [HOME] }} error={error} />);
  expect(question()).toHaveAttribute('aria-invalid', 'true');
  await waitFor(() => expect(question()).toHaveFocus());
  fireEvent.change(question(), { target: { value: 'different' } });
  rerender(<Form me={{ addresses: [HOME] }} error={{ ...error }} />);
  expect(box()).toHaveAttribute('aria-invalid', 'true');
});
