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
import { beforeEach, describe, expect, it } from 'vitest';
import { reply, serveFetch } from '../../test/fetch.js';
import PermitsPublicTab from '../../modules/permits/PermitsPublicTab.jsx';
import RecordsPublicTab from '../../modules/records/RecordsPublicTab.jsx';
import TransparencyPublicTab from '../transparency/TransparencyPublicTab.jsx';
import ComplaintsPublicTab from '../../modules/complaints/ComplaintsPublicTab.jsx';
import DirectoryPublicTab from '../../modules/communications/directory/DirectoryPublicTab.jsx';
import NoticesPublicTab from '../../modules/communications/notices/NoticesPublicTab.jsx';

let routes;

beforeEach(() => {
  routes = {
    'GET /api/complaints/public-log': () => reply({ items: [] }),
    'GET /api/records/public': () => reply([]),
  };
  serveFetch(routes);
});

describe('public lists that cannot be loaded', () => {
  it.each([
    ['complaint log', () => <ComplaintsPublicTab onRequireAuth={() => {}} initialItemId="log" />, 'GET /api/complaints/public-log'],
    ['records', () => <RecordsPublicTab />, 'GET /api/records/public'],
    ['permits', () => <PermitsPublicTab />, null],
    ['transparency', () => <TransparencyPublicTab />, null],
    ['directory', () => <DirectoryPublicTab />, null],
    ['notices', () => <NoticesPublicTab />, null],
  ])('%s: a failed load offers a retry instead of looking empty', async (_name, ui, route) => {
    if (route) delete routes[route];
    render(ui());
    expect(await screen.findByRole('alert')).toHaveTextContent('Service unavailable');
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument();
    expect(screen.queryByText(/^No /)).not.toBeInTheDocument();
  });
});
