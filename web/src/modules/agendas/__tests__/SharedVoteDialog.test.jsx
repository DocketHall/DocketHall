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
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import { sentBodies, serveApi } from '../../../test/api.js';
import AgendaMinutesTab from '../AgendaMinutesTab.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const item = (id, section, fields = {}) => ({
  id, position: id, title: `Matter ${id}`, section, minutes_action: '', minutes_motion_by: '', minutes_second_by: '', minutes_vote: '', minutes_notes: '',
  minutes_roll_call: [], ordinance_number: '', ...fields,
});
const agenda = {
  id: 10, title: 'June', body: '', minutes_attendance: '', minutes_notes: '', minutes_status: 'draft', has_uploaded_minutes: false, uploaded_minutes_name: '',
  items: [item(1, 'Consent'), item(2, 'Consent'), item(3, 'Consent'), item(4, 'Consent', { minutes_action: 'Tabled' }), item(5, 'New Business'), item(6, 'New Business')],
};
const URL = '/api/agendas/10/shared-vote';
let routes;

beforeEach(() => {
  mockApi.mockReset();
  routes = { '/api/agendas/council-members': { members: ['Lee', 'Ito'] }, '/api/agendas/council-members?body=': { members: ['Lee', 'Ito'] } };
  serveApi(mockApi, routes);
});

it('records one vote for the items that were not pulled', async () => {
  const onAgendaUpdated = vi.fn();
  render(<AgendaMinutesTab agenda={agenda} onAgendaUpdated={onAgendaUpdated} />);
  // Only the consent agenda has the button.
  fireEvent.click(screen.getByRole('button', { name: 'Record One Vote for These Items' }));
  const dialog = within(screen.getByRole('dialog'));
  expect(dialog.queryByText('4. Matter 4')).toBeNull();
  fireEvent.click(dialog.getByLabelText('2. Matter 2'));
  fireEvent.change(dialog.getByLabelText('Motion By'), { target: { value: 'Lee' } });
  fireEvent.click(await dialog.findByRole('button', { name: 'All Ayes' }));
  routes[`POST ${URL}`] = agenda;
  fireEvent.click(dialog.getByRole('button', { name: 'Record Vote for 2 Items' }));
  await waitFor(() => expect(onAgendaUpdated).toHaveBeenCalledWith(agenda));
  expect(sentBodies(mockApi, 'POST', URL)).toEqual([expect.objectContaining({
    item_ids: [1, 3], minutes_motion_by: 'Lee', minutes_action: 'Passed', minutes_vote: '2-0',
  })]);
  expect(screen.queryByRole('dialog')).toBeNull();
});

it('is not for a single item', () => {
  render(<AgendaMinutesTab agenda={agenda} />);
  fireEvent.click(screen.getByRole('button', { name: 'Record One Vote for These Items' }));
  const dialog = within(screen.getByRole('dialog'));
  fireEvent.click(dialog.getByLabelText('1. Matter 1'));
  fireEvent.click(dialog.getByLabelText('2. Matter 2'));
  expect(dialog.getByRole('button', { name: 'Record Vote for 1 Item' })).toHaveAttribute('aria-disabled', 'true');
});

it('is gone once the minutes are approved', () => {
  render(<AgendaMinutesTab agenda={{ ...agenda, minutes_status: 'approved' }} />);
  expect(screen.queryByRole('button', { name: 'Record One Vote for These Items' })).toBeNull();
});
