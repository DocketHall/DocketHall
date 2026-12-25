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
import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import SentConfirmation from '../SentConfirmation.jsx';

const Form = ({ number }) => (
  <>
    <input aria-label="Subject" />
    {number && <SentConfirmation key={number} heading={`Your number is ${number}`} />}
  </>
);

it('moves the focus to the number, and again for the next one', () => {
  const { rerender } = render(<Form number="A-1" />);
  expect(screen.getByRole('heading', { name: 'Your number is A-1' })).toHaveFocus();
  rerender(<Form number="A-2" />);
  expect(screen.getByRole('heading', { name: 'Your number is A-2' })).toHaveFocus();
});

it('takes the focus from a box of the form just sent, as after pressing Enter in it', () => {
  const Sent = ({ number }) => (
    <form>
      <input aria-label="Subject" />
      {number && <SentConfirmation heading={`Your number is ${number}`} />}
    </form>
  );
  const { rerender } = render(<Sent />);
  screen.getByLabelText('Subject').focus();
  rerender(<Sent number="A-1" />);
  expect(screen.getByRole('heading', { name: 'Your number is A-1' })).toHaveFocus();
});

it('leaves somebody who is typing in another form where they are', () => {
  const { rerender } = render(<Form />);
  screen.getByLabelText('Subject').focus();
  rerender(<Form number="A-1" />);
  expect(screen.getByLabelText('Subject')).toHaveFocus();
});
