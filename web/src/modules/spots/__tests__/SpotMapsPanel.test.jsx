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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import { ApiError } from '../../../core/http.js';
import SpotMapsPanel from '../SpotMapsPanel.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));

const maps = [{ id: 1, name: 'Marina', permit_type_id: 5, is_active: true, scene_above: '', scene_below: '', group_style: '', groups: [] }];
const permitTypes = [{ id: 5, name: 'Slip permit' }, { id: 6, name: 'Rack permit' }];
const show = (props) => render(<SpotMapsPanel maps={maps} permitTypes={permitTypes} {...props} />);
const choice = () => screen.getByLabelText('Issue this permit with each spot');

beforeEach(() => mockApi.mockReset());

describe('the permit issued with each spot', () => {
  it('is chosen by staff who manage permits', async () => {
    serveApi(mockApi, { 'PATCH /api/calendar/spots/maps/1': maps[0] });
    show({ canChoosePermit: true });
    fireEvent.change(choice(), { target: { value: '6' } });
    await waitFor(() => expect(apiCalls(mockApi, 'PATCH', '/api/calendar/spots/maps/1')).toHaveLength(1));
    expect(apiCalls(mockApi, 'PATCH', '/api/calendar/spots/maps/1')[0][1].body).toEqual({ permit_type_id: 6 });
    await waitFor(() => expect(choice()).toBeEnabled());
  });

  it('is shown to other staff, with why they cannot change it', () => {
    show({ canChoosePermit: false });
    expect(choice()).toBeDisabled();
    expect(choice()).toHaveDisplayValue('Slip permit');
    expect(choice()).toHaveAccessibleDescription(/only staff who manage permits can change it/);
    expect(screen.getByRole('checkbox', { name: 'Shown to the public' })).toBeEnabled();
  });
});

describe('the description of a map', () => {
  it('is saved when the box is left, with what it held before', async () => {
    serveApi(mockApi, { 'PATCH /api/calendar/spots/maps/1': maps[0] });
    show({ maps: [{ ...maps[0], description: 'By the pier' }] });
    const box = screen.getByRole('textbox', { name: 'Description' });
    expect(box).toHaveValue('By the pier');
    expect(box).toHaveAccessibleDescription('Residents see this above the map.');
    fireEvent.change(box, { target: { value: 'East dock' } });
    fireEvent.blur(box);
    await waitFor(() => expect(apiCalls(mockApi, 'PATCH', '/api/calendar/spots/maps/1')).toHaveLength(1));
    expect(apiCalls(mockApi, 'PATCH', '/api/calendar/spots/maps/1')[0][1]).toMatchObject({
      body: { description: 'East dock' }, opened: { description: 'By the pier' },
    });
  });
});

describe('laying out a map', () => {
  const place = (over) => ({ id: 9, label: '', pos_row: 1, pos_col: 1, price_cents: null, spots: [{ id: 91, label: '7', row: 1, col: 1, is_blocked: false }], ...over });
  const laidOut = [{ ...maps[0], groups: [place(), place({ id: 10, label: 'North', pos_col: 2, spots: [] })] }];
  const spoken = () => document.getElementById('cd-announcer-polite').textContent;

  it('moves a group without losing the focus, and says where it is now', async () => {
    let finish;
    serveApi(mockApi, { 'PATCH /api/calendar/spots/groups/10': () => new Promise((resolve) => { finish = () => resolve(laidOut[0]); }) });
    show({ maps: laidOut });
    const down = screen.getByRole('button', { name: 'Move North down' });
    down.focus();
    fireEvent.click(down);
    fireEvent.click(down);
    expect(down).toHaveFocus();
    expect(down).toBeEnabled();
    await waitFor(() => expect(finish).toBeDefined());
    finish();
    await waitFor(() => expect(spoken()).toBe('North is now in diagram row 2, column 2'));
    expect(apiCalls(mockApi, 'PATCH', '/api/calendar/spots/groups/10')).toHaveLength(1);
    expect(screen.getByRole('button', { name: 'Move North up' })).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByRole('button', { name: 'Move Group 1 right' })).toBeInTheDocument();
  });

  it('says that a spot was blocked', async () => {
    serveApi(mockApi, { 'PATCH /api/calendar/spots/spots/91': laidOut[0] });
    show({ maps: laidOut });
    fireEvent.click(screen.getByRole('button', { name: 'Spot 7 open, Group 1' }));
    await waitFor(() => expect(spoken()).toBe('Spot 7 is blocked'));
  });

  it('adds a group, and numbers the next one on from it', async () => {
    const GROUPS = '/api/calendar/spots/maps/1/groups';
    const routes = { [`POST ${GROUPS}`]: () => { throw new Error('Try later'); } };
    serveApi(mockApi, routes);
    show({ maps: laidOut });
    const box = (label) => screen.getByLabelText(label);
    fireEvent.change(box('Name (rack, section, area)'), { target: { value: 'East' } });
    fireEvent.change(box(/^Rows/), { target: { value: '3' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add spots' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(box('Name (rack, section, area)')).toHaveValue('East');
    routes[`POST ${GROUPS}`] = laidOut[0];
    fireEvent.click(screen.getByRole('button', { name: 'Add spots' }));
    await waitFor(() => expect(box('Name (rack, section, area)')).toHaveValue(''));
    expect(apiCalls(mockApi, 'POST', GROUPS)[1][1].body).toEqual({ label: 'East', rows: 3, cols: 2, first_number: 1, prefix: '', pos_row: 1, pos_col: 1 });
    expect(box(/^First number/)).toHaveValue(7);
    expect(box(/^Rows/)).toHaveValue(3);
  });

  it('shows on the form why a map or group was refused', async () => {
    serveApi(mockApi, {
      'POST /api/calendar/spots/maps': new ApiError('A map with that name already exists', 409, [{ loc: ['body', 'name'], msg: 'A map with that name already exists' }]),
    });
    show({ maps: laidOut });
    const name = screen.getByLabelText(/^New map name/);
    fireEvent.change(name, { target: { value: 'Marina' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add map' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('A map with that name already exists');
    await waitFor(() => expect(name).toHaveFocus());
    expect(name).toHaveValue('Marina');
  });
});
