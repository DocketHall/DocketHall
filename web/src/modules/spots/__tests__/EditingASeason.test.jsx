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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import { rowAction } from '../../../test/rowMenu.js';
import { ApiError } from '../../../core/http.js';
import SpotPeriodsPanel from '../SpotPeriodsPanel.jsx';
import { addressNow, backTo, goTo } from '../../../test/editAddress.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));

const season = {
  id: 8, name: 'Summer docks', sales_open_at: '2031-03-01T08:00', sales_close_at: '', starts_at: '2031-04-01T00:00', ends_at: '2031-10-31T23:59',
  price_cents: 4000, hold_minutes: 10, fields: [{ key: 'boat', label: 'Boat name', type: 'text', options: [], required: true }], waiver_text: '',
  address_required: false, attachment_required: false, attachment_label: '', is_active: true, map_ids: [1], pay_later_days: 0, pay_later_instructions: '', link_name: 'docks', on_sale: true,
};
const URL = '/api/calendar/spots/periods/8';
const show = () => render(<SpotPeriodsPanel maps={[{ id: 1, name: 'Marina' }]} periods={[season]} />);
const press = (name) => fireEvent.click(screen.getByRole('button', { name }));

beforeEach(() => mockApi.mockReset());

describe('editing a season', () => {
  it('writes the dates as people read them', () => {
    show();
    expect(screen.getByRole('cell', { name: '1 Mar 2031, 8:00 AM' })).toBeInTheDocument();
    expect(screen.getByRole('cell', { name: '1 Apr 2031 to 31 Oct 2031' })).toBeInTheDocument();
  });

  it('says that a season on sale is hidden while none of its maps is shown', () => {
    const panel = (shown) => <SpotPeriodsPanel maps={[]} periods={[{ ...season, has_shown_map: shown }]} />;
    const { rerender } = render(panel(false));
    expect(screen.getByText('Hidden: none of its maps is shown to the public')).toBeInTheDocument();
    rerender(panel(true));
    expect(screen.getByText('On sale')).toBeInTheDocument();
  });

  it('moves to the form, and back to the row after saving', async () => {
    serveApi(mockApi, { [`PUT ${URL}`]: season });
    show();
    fireEvent.click(rowAction('Edit Summer docks'));
    expect(screen.getByRole('heading', { name: 'Edit Summer docks' })).toHaveFocus();
    press('Save');
    await waitFor(() => expect(screen.getByRole('button', { name: 'More actions for Summer docks' })).toHaveFocus());
    expect(apiCalls(mockApi, 'PUT', URL)).toHaveLength(1);
  });

  it('marks the date that was refused and keeps what was typed', async () => {
    const msg = 'Sales must close after they open';
    serveApi(mockApi, { [`PUT ${URL}`]: new ApiError(msg, 400, [{ loc: ['body', 'sales_close_at'], msg }, { loc: ['body', 'sales_open_at'], msg: '' }]) });
    show();
    fireEvent.click(rowAction('Edit Summer docks'));
    const closes = screen.getByLabelText('Sales close');
    fireEvent.change(closes, { target: { value: '2031-02-01T08:00' } });
    press('Save');
    expect(await screen.findByRole('alert')).toHaveTextContent(msg);
    await waitFor(() => expect(closes).toHaveFocus());
    expect(closes).toHaveValue('2031-02-01T08:00');
    expect(screen.getByLabelText(/^Sales open/)).toHaveAttribute('aria-invalid', 'true');
  });

  it('sends a new season whole, and marks a price that is no amount', async () => {
    serveApi(mockApi, { 'POST /api/calendar/spots/periods': season });
    show();
    const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
    type(/^Name/, 'Winter show');
    type(/^Sales open/, '2031-11-01T08:00');
    type(/^Starts/, '2031-12-01T08:00');
    type(/^Ends/, '2031-12-02T17:00');
    type(/^Price per spot/, 'lots');
    fireEvent.click(screen.getByRole('checkbox', { name: 'Marina' }));
    press('Add a question');
    fireEvent.change(screen.getByLabelText(/^Question 1/, { selector: 'input' }), { target: { value: 'Stall size' } });
    fireEvent.change(screen.getByLabelText('Answer type'), { target: { value: 'select' } });
    type(/^Choices/, 'Small, Large');
    press('Save');
    await waitFor(() => expect(screen.getByLabelText(/^Price per spot/)).toHaveAttribute('aria-invalid', 'true'));
    expect(mockApi).not.toHaveBeenCalled();
    type(/^Price per spot/, '12.50');
    press('Save');
    await waitFor(() => expect(screen.getByLabelText(/^Name/)).toHaveValue(''));
    expect(apiCalls(mockApi, 'POST', '/api/calendar/spots/periods')[0][1].body).toEqual({
      name: 'Winter show', sales_open_at: '2031-11-01T08:00', sales_close_at: '', starts_at: '2031-12-01T08:00', ends_at: '2031-12-02T17:00',
      price_cents: 1250, hold_minutes: 10, map_ids: [1], waiver_text: '', address_required: false, attachment_required: false, attachment_label: '',
      is_active: true, pay_later_days: 0, pay_later_instructions: '', link_name: '', residents_only: false, household_limit: 0,
      renewals_from_id: null, renewals_until: '', renewals_most_seasons: 0,
      fields: [{ key: 'stall_size', label: 'Stall size', type: 'select', required: false, options: ['Small', 'Large'] }],
    });
  });

  it('says that a map is needed instead of refusing to save without a word', async () => {
    show();
    fireEvent.click(rowAction('Edit Summer docks'));
    fireEvent.click(screen.getByRole('checkbox', { name: 'Marina' }));
    press('Save');
    expect(await screen.findByRole('alert')).toHaveTextContent('Choose at least one map');
    expect(mockApi).not.toHaveBeenCalled();
  });

  it('keeps the focus on the questions while they are added and removed', () => {
    show();
    press('Add a question');
    expect(screen.getByLabelText(/^Question 1/, { selector: 'input' })).toHaveFocus();
    press('Remove question 1');
    expect(screen.getByRole('button', { name: 'Add a question' })).toHaveFocus();
  });
});

describe('the address of a season being edited', () => {
  afterEach(() => goTo('/'));

  it('opens it again after a reload, and Back closes it', async () => {
    goTo('/app/spots/periods?edit=season-8');
    show();
    expect(screen.getByRole('heading', { name: 'Edit Summer docks' })).toBeInTheDocument();
    backTo('/app/spots/periods');
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Edit Summer docks' })).toBeNull());
    fireEvent.click(rowAction('Edit Summer docks'));
    expect(addressNow()).toBe('/app/spots/periods?edit=season-8');
  });

  it('opens nothing for a season that is gone', () => {
    goTo('/app/spots/periods?edit=season-9');
    show();
    expect(screen.queryByRole('heading', { name: /^Edit / })).toBeNull();
  });
});
