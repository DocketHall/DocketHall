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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import CoreShell from '../../../core/CoreShell.jsx';
import { ToastProvider } from '../../../core/toast.jsx';
import { serveApi } from '../../../test/api.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const SUBS = '/api/agendas/council/submissions';
const items = (...entries) => entries.map(([section, label]) => ({ section, label }));
const STAFF = items(['agendas', 'Manage Agendas'], ['agendas/queue', 'Submission Backlog'], ['preferences-agenda', 'Agenda Preferences']);
const MEMBER = items(['finalized-agendas', 'Finalized Agendas'], ['council', 'Propose Agenda Item']);

let staffItems;

beforeEach(() => {
  localStorage.clear();
  mockApi.mockReset();
  staffItems = STAFF;
  serveApi(mockApi, {
    '/api/me': { id: 1, username: 'clerk', role: 'admin', permissions: ['*'] },
    '/api/modules': () => ({ modules: [{
      id: 'agendas', name: 'Agendas',
      nav_groups: [{ section_title: 'Staff', items: staffItems }, { section_title: 'Member', items: MEMBER }],
    }] }),
    '/api/branding': { city_title: 'Springfield' },
    '/api/agendas': [],
    '/api/agendas/templates': [],
    '/api/agendas/backlog': [],
    '/api/agendas/preferences': { bodies: ['Town Council'], sections: [], categories: [] },
    '/api/agendas/council/targets': [],
    [SUBS]: [],
    [`POST ${SUBS}`]: { id: 5, title: 'Crosswalk', status: 'pending' },
  });
});

afterEach(() => window.history.replaceState(null, '', '/'));

function openPage(path) {
  window.history.replaceState(null, '', path);
  render(<ToastProvider><CoreShell /></ToastProvider>);
}

const menu = () => within(screen.getByRole('navigation', { name: 'Workspace navigation' }));
const highlighted = () => menu().getAllByRole('link').filter((link) => link.getAttribute('aria-current') === 'page').map((link) => link.textContent.trim());
const staffMenuShows = () => expect(menu().getByRole('tab', { name: 'Staff / Admin' })).toHaveAttribute('aria-selected', 'true');

describe('the staff menu around the submission backlog', () => {
  it.each(['/app/agendas/queue', '/app/agendas/queue/add'])('highlights the backlog at %s', async (path) => {
    openPage(path);
    await screen.findByRole('heading', { level: 1, name: 'Submission Backlog' });
    expect(highlighted()).toEqual(['Submission Backlog']);
  });

  it('highlights Manage Agendas when the menu has no entry for the backlog', async () => {
    staffItems = items(['agendas', 'Manage Agendas'], ['agendas-other', 'Another Page']);
    openPage('/app/agendas/queue/add');
    await screen.findByRole('heading', { level: 1, name: 'Submission Backlog' });
    expect(highlighted()).toEqual(['Manage Agendas']);
  });

  it('keeps staff in the staff menu while they submit a proposal and go back', async () => {
    openPage('/app/agendas/queue');
    fireEvent.click(await screen.findByRole('button', { name: '+ Submit Proposal' }));
    const title = await screen.findByRole('heading', { level: 1, name: 'Propose Agenda Item' });
    await waitFor(() => expect(title).toHaveFocus());
    staffMenuShows();
    expect(highlighted()).toEqual(['Submission Backlog']);

    fireEvent.change(screen.getByLabelText('Item Title (required)'), { target: { value: 'Crosswalk' } });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Item' }));
    await screen.findByText('Agenda item submitted for staff review.', { selector: '.ok-msg' });
    staffMenuShows();

    fireEvent.click(screen.getByRole('button', { name: /Back to Proposals/ }));
    const list = await screen.findByRole('heading', { level: 1, name: 'Submission Backlog' });
    await waitFor(() => expect(list).toHaveFocus());
    staffMenuShows();
    expect(window.location.pathname).toBe('/app/agendas/queue');
  });

  it('still opens the members\' form in the member menu', async () => {
    openPage('/app/council');
    await screen.findByRole('heading', { level: 1, name: 'Propose Agenda Item' });
    await waitFor(() => expect(highlighted()).toEqual(['Propose Agenda Item']));
    expect(screen.queryByRole('button', { name: /Back to Proposals/ })).not.toBeInTheDocument();
  });
});
