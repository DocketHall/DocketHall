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
import { afterEach, expect, it, vi } from 'vitest';
import { reply, serveFetch } from '../../../../test/fetch.js';
import NoticesPublicTab from '../NoticesPublicTab.jsx';

afterEach(() => { vi.unstubAllGlobals(); });

const notice = (id) => ({ id, title: `Notice ${id}`, category: 'public_notice', publish_at: '2020-01-02T12:00:00Z' });
const page = (from, count) => Array.from({ length: count }, (_, i) => notice(from + i));

it.each(['99999', 'none'])('says that the notice in the address was not found (%s)', async (id) => {
  serveFetch({ 'GET /api/notices/public': () => reply([notice(1)]) });
  render(<NoticesPublicTab initialItemId={id} />);
  expect(await screen.findByText('That notice was not found.')).toBeInTheDocument();
  expect(screen.getByText('Notice 1')).toBeInTheDocument();
});

it('finds a linked notice that is further down the list than what loads first', async () => {
  serveFetch({
    'GET /api/notices/public': () => reply(page(1, 100)),
    'GET /api/notices/public?offset=100': () => reply(page(101, 5)),
  });
  render(<NoticesPublicTab initialItemId="103" />);
  await waitFor(() => expect(screen.getByText('Notice 103')).toBeInTheDocument());
  expect(screen.queryByText(/was not found/)).toBeNull();
});

it('tells an empty search from a city without notices', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => reply([])));
  render(<NoticesPublicTab />);
  expect(await screen.findByText(/^No active notices/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('Search notices, bids, and jobs'), { target: { value: 'zebra' } });
  expect(await screen.findByText('Nothing matches your search or category.')).toBeInTheDocument();
});
