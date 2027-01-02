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
import PublishPastMeetingsPage from '../pastMeetings/PublishPastMeetingsPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const meeting = (id, over) => ({
  id, title: `Meeting ${id}`, body: 'City Council', meeting_date: '2012-05-08', packet: 'a.pdf', minutes: '', attachments: 0,
  minutes_approved: false, may_be_closed: false, may_list_people: false, still_reading: false, ...over,
});
let waiting;
let answer;
let sent;

beforeEach(() => {
  waiting = [meeting(1), meeting(2, { may_be_closed: true }), meeting(3, { still_reading: true }), meeting(4), meeting(5, { may_list_people: true })];
  sent = [];
  answer = () => ({ published: 1, refused: [] });
  mockApi.mockReset();
  mockApi.mockImplementation(async (path, opts = {}) => {
    if (opts.method !== 'POST') return waiting;
    sent.push(JSON.parse(opts.body));
    return answer();
  });
});

const open = async () => {
  const onNavigate = vi.fn();
  render(<PublishPastMeetingsPage onNavigate={onNavigate} />);
  await screen.findByRole('button', { name: 'Open City Council, 8 May 2012, Meeting 1' });
  return onNavigate;
};
const box = (id) => screen.getByRole('checkbox', { name: new RegExp(`Meeting ${id}$`) });

it('selects all but those that look closed or are still being read', async () => {
  await open();
  expect(screen.getByRole('button', { name: /^Publish 0/ })).toBeDisabled();
  fireEvent.click(screen.getByRole('button', { name: 'Select All' }));
  expect([1, 2, 3, 4, 5].map((id) => box(id).checked)).toEqual([true, false, false, true, false]);
  fireEvent.click(box(2));
  fireEvent.click(box(1));
  fireEvent.click(screen.getByRole('checkbox', { name: /^Approve their minutes/ }));
  fireEvent.change(screen.getByLabelText(/^Reason for publishing/), { target: { value: ' Old files ' } });
  fireEvent.click(screen.getByRole('button', { name: 'Publish 2 Meetings' }));
  await waitFor(() => expect(sent).toEqual([{ agenda_ids: [4, 2], approve_minutes: true, reason: 'Old files' }]));
});

it('keeps one that could not be published, with the reason', async () => {
  await open();
  answer = () => { waiting = [meeting(1)]; return { published: 1, refused: [{ id: 1, problem: 'It fails the checks.' }] }; };
  fireEvent.click(screen.getByRole('button', { name: 'Select All' }));
  fireEvent.click(screen.getByRole('button', { name: 'Publish 2 Meetings' }));
  expect(await screen.findByText('It fails the checks.')).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByText('Meeting 4')).toBeNull());
  expect(screen.getByRole('button', { name: 'Publish 1 Meeting' })).toBeEnabled();
});

it('opens a meeting to check it, and clears the selection', async () => {
  const onNavigate = await open();
  fireEvent.click(screen.getByRole('button', { name: /^Open .*Meeting 2$/ }));
  expect(onNavigate).toHaveBeenCalledWith('#agendas/2');
  fireEvent.click(screen.getByRole('button', { name: 'Select All' }));
  fireEvent.click(screen.getByRole('button', { name: 'Clear Selection' }));
  expect(box(1)).not.toBeChecked();
});

it('says when none is waiting', async () => {
  waiting = [];
  render(<PublishPastMeetingsPage onNavigate={() => {}} />);
  expect(await screen.findByText('No imported meetings are waiting to be published.')).toBeInTheDocument();
});
