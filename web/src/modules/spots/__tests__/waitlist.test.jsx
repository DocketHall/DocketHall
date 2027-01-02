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
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import { rowAction } from '../../../test/rowMenu.js';
import SpotWaitlist from '../SpotWaitlist.jsx';
import SpotWaitlistPanel from '../SpotWaitlistPanel.jsx';

const mockApi = vi.fn();
const mockPublic = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/publicFetch.js', async (original) => ({ ...(await original()), publicFetch: (...args) => mockPublic(...args) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));

const PUBLIC = '/api/calendar/spots/public/maps/3/waitlist';
const LIST = '/api/calendar/spots/maps/3/waitlist';
const MAP = { id: 3, name: 'Dock', waitlist: 'everyone', groups: [{ id: 1, spots: [{ id: 11, label: '1' }, { id: 12, label: '2', is_blocked: true }] }] };
const SEASON = { id: 8, name: 'Slips', is_active: true, map_ids: [3] };
const PERSON = {
  id: 5, place: 1, name: 'Pat Lee', email: 'pat@example.com', phone: '', note: '18 foot boat', staff_note: '', joined_on: '2025-05-01',
  offered_spot: '', offered_period: '', offered_until: '', offer_open: false,
};
const list = (over) => serveApi(mockPublic, { [PUBLIC]: { waitlist: 'everyone', waiting: 2, may_join: 'yes', mine: null, ...over } });

beforeEach(() => {
  mockApi.mockReset();
  mockPublic.mockReset();
});

it('shows nothing for a place without a list', async () => {
  list({ waitlist: '', waiting: 0, may_join: 'no' });
  const { container } = render(<SpotWaitlist me={null} mapId="3" />);
  await waitFor(() => expect(mockPublic).toHaveBeenCalled());
  expect(container).toBeEmptyDOMElement();
});

it('lets somebody join', async () => {
  list();
  serveApi(mockApi, { [`POST ${PUBLIC}`]: { waitlist: 'everyone', waiting: 3, may_join: 'yes', mine: null } });
  render(<SpotWaitlist me={null} mapId="3" />);
  expect(await screen.findByText(/2 people are waiting/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/^Name for the waiting list/), { target: { value: 'Pat Lee' } });
  fireEvent.click(screen.getByRole('button', { name: 'Join the waiting list' }));
  await waitFor(() => expect(apiCalls(mockApi, 'POST', PUBLIC)[0][1].body).toMatchObject({ name: 'Pat Lee' }));
});

it.each([['sign_in', /Sign in or create an account/], ['confirm_email', /confirm your email address/], ['verify_address', /verify your address/], ['spots_free', /Reserve an open spot below/], ['no', /contact city hall/]])(
  'says what to do first: %s', async (may_join, said) => {
    list({ may_join });
    render(<SpotWaitlist me={null} mapId="3" />);
    expect(await screen.findByText(said)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Join the waiting list' })).toBeNull();
  },
);

it('shows the place and the spot that is kept', async () => {
  list({ mine: { place: 2, joined_on: '2025-05-01', offered_spot: '4', offered_period: 'Slips', offered_until: '2031-03-15T12:00' } });
  render(<SpotWaitlist me={null} mapId="3" />);
  expect(await screen.findByText('You are number 2.')).toBeInTheDocument();
  expect(screen.getByText(/Spot 4 is kept for you for Slips until 15 Mar 2031, 12:00 PM/)).toBeInTheDocument();
});

it('offers a free spot to somebody on the list', async () => {
  serveApi(mockApi, { [LIST]: [PERSON], 'POST /api/calendar/spots/waitlist/5/offer': PERSON });
  render(<SpotWaitlistPanel maps={[MAP]} periods={[SEASON]} />);
  await screen.findByText('Pat Lee');
  fireEvent.click(rowAction('Offer a spot to Pat Lee'));
  expect(screen.getByRole('heading', { name: 'Offer a spot to Pat Lee' })).toHaveFocus();
  expect(screen.queryByRole('option', { name: '2' })).toBeNull();
  fireEvent.change(screen.getByLabelText(/^Spot/), { target: { value: '11' } });
  fireEvent.change(screen.getByLabelText(/^Kept for them until/), { target: { value: '2031-03-15T12:00' } });
  fireEvent.click(screen.getByRole('button', { name: 'Offer the spot' }));
  await waitFor(() => expect(apiCalls(mockApi, 'POST', '/api/calendar/spots/waitlist/5/offer')[0][1].body).toEqual({ period_id: 8, spot_id: 11, until: '2031-03-15T12:00' }));
});

it('says where to turn a list on', () => {
  render(<SpotWaitlistPanel maps={[{ ...MAP, waitlist: '' }]} periods={[]} />);
  expect(screen.getByText(/No map has a waiting list/)).toBeInTheDocument();
});
