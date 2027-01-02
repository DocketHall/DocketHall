/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { stubFetch } from '../../../test/fetch.js';
import { isPublicTabAllowed } from '../../../public/home/tabs.js';
import ReservePublicTab from '../ReservePublicTab.jsx';

const period = (id, name, onSale) => ({
  id, name, link_name: 'lockers', on_sale: onSale, sales_open_at: '2099-01-01T08:00',
  starts_at: '2099-04-01T00:00', ends_at: '2099-10-31T23:59', price_cents: 4000, hold_minutes: 10, pay_later_days: 0,
  maps: [{ id: 1, name: 'North', description: 'Beside the park.' }],
});

describe('reservation pages', () => {
  beforeEach(() => {
    history.replaceState(null, '', '/reserve');
    stubFetch({
      '/api/calendar/facilities/public': {
        facilities: [{ id: 3, name: 'Town Hall', description: 'Seats sixty.', daily_fee: '$50.00', hourly_fee: '' }],
        booked_slots: [],
      },
      '/api/calendar/facilities/public/3/price': { total_cents: 5000, total_text: '$50.00', detail: '' },
      '/api/calendar/spots/public': { periods: [period(1, 'Lockers next', false), period(2, 'Lockers now', true)] },
      '/api/calendar/spots/public/maps/1/waitlist': { waitlist: '', waiting: 0, may_join: 'no', mine: null },
      '/api/calendar/spots/public/periods': { id: 1, name: 'North', groups: [] },
      '/api/calendar/programs/public': [
        { id: 7, title: 'Camp', category: 'Camp', status: 'open', fee_text: '$20.00', capacity: 0, start_date: '2099-01-01' },
      ],
    });
  });

  afterEach(() => vi.unstubAllGlobals());

  const show = (props) => render(<ReservePublicTab features={{}} modules={['spots']} onSelect={() => {}} {...props} />);

  it('lists everything the city rents, each with its own address', async () => {
    const onSelect = vi.fn();
    show({ onSelect });
    const hall = await screen.findByRole('link', { name: 'Town Hall' });
    expect(hall).toHaveAttribute('href', '/reserve/facility-3-town-hall');
    expect(await screen.findByRole('link', { name: 'Lockers now' })).toHaveAttribute('href', '/reserve/lockers');
    expect(await screen.findByRole('link', { name: 'Camp' })).toHaveAttribute('href', '/reserve/program-7-camp');
    expect(screen.queryByRole('link', { name: 'Lockers next' })).toBeNull();
    fireEvent.click(hall);
    expect(onSelect).toHaveBeenCalledWith('facility-3-town-hall');
  });

  it('leaves out kinds that are switched off', async () => {
    show({ features: { reservations: false, programs: false }, modules: ['permits'] });
    expect(await screen.findByText('There is nothing to reserve online right now.')).toBeInTheDocument();
    expect(fetch.mock.calls.map(([url]) => url)).toEqual(['/api/payments/config']);
  });

  it('offers what a module rents when the city rents nothing else', async () => {
    show({ features: { reservations: false, programs: false } });
    expect(await screen.findByRole('link', { name: 'Lockers now' })).toBeInTheDocument();
    expect(isPublicTabAllowed('reserve', ['spots'])).toBe(true);
    expect(isPublicTabAllowed('reserve', ['permits'])).toBe(false);
  });

  it('shows one facility by its id, whatever its name has become', async () => {
    show({ slug: 'facility-3-old-name' });
    expect(await screen.findByRole('heading', { level: 1, name: 'Town Hall' })).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Submit Reservation Request' })).toBeInTheDocument();
    expect(screen.getByLabelText(/^Facility/)).toHaveValue('3');
    expect(screen.queryByText('Camp')).toBeNull();
  });

  it('shows the season on sale at a spot rental address', async () => {
    show({ slug: 'lockers' });
    expect(await screen.findByRole('heading', { level: 1, name: 'Lockers now' })).toBeInTheDocument();
    expect(await screen.findByLabelText('What to reserve')).toHaveValue('2');
  });

  it('opens the registration form of one program', async () => {
    show({ slug: 'program-7-camp' });
    expect(await screen.findByRole('button', { name: 'Complete Registration' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Camp' })).toBeInTheDocument();
  });

  it.each(['no-such-thing', 'facility-99-gone', 'program-99'])('says that %s is not offered', async (slug) => {
    show({ slug });
    expect(await screen.findByRole('heading', { name: 'Not available' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'See what the city rents' })).toHaveAttribute('href', '/reserve');
  });
});
