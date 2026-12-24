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
import { render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { watchRequiredFields } from '../emptyRequiredFields.js';

let stop = () => {};
afterEach(() => stop());

const invalid = (name) => screen.getByLabelText(name).getAttribute('aria-invalid');

it('says that required fields are not wrong yet, whenever they appear', async () => {
  const { rerender } = render(<input aria-label="Early" required />);
  stop = watchRequiredFields();
  expect(invalid('Early')).toBe('false');
  rerender(<form><input aria-label="Late" required /><select aria-label="Choice" required /><input aria-label="Optional" /></form>);
  await waitFor(() => expect(invalid('Late')).toBe('false'));
  expect(invalid('Choice')).toBe('false');
  expect(invalid('Optional')).toBeNull();
});

it('leaves a field that a form has marked wrong, until the form clears it', async () => {
  stop = watchRequiredFields();
  const { rerender } = render(<input aria-label="Email" required aria-invalid />);
  await new Promise((resolve) => { setTimeout(resolve); });
  expect(invalid('Email')).toBe('true');
  rerender(<input aria-label="Email" required />);
  await waitFor(() => expect(invalid('Email')).toBe('false'));
});
