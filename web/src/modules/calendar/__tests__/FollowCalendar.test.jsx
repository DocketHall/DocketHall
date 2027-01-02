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
import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import FollowCalendar from '../public/FollowCalendar.jsx';

it('gives the address for everything, or for one board', () => {
  render(<FollowCalendar boards={['Parks & Trails']} />);
  fireEvent.click(screen.getByText('Subscribe to This Calendar'));
  expect(screen.getByLabelText('Calendar Address')).toHaveValue(`${window.location.origin}/api/calendar/public/feed.ics`);
  fireEvent.change(screen.getByLabelText('What to Follow'), { target: { value: 'Parks & Trails' } });
  const path = '/api/calendar/public/feed.ics?board=Parks+%26+Trails';
  expect(screen.getByLabelText('Calendar Address')).toHaveValue(`${window.location.origin}${path}`);
  expect(screen.getByRole('link', { name: 'Open in My Calendar App' })).toHaveAttribute('href', `webcal://${window.location.host}${path}`);
});

it('offers no choice when no board has a meeting', () => {
  render(<FollowCalendar boards={[]} />);
  fireEvent.click(screen.getByText('Subscribe to This Calendar'));
  expect(screen.queryByLabelText('What to Follow')).toBeNull();
});
