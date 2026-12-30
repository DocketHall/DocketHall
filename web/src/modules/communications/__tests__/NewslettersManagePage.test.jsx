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
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import NewslettersManagePage from '../newsletters/NewslettersManagePage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));

const URL = '/api/communications/newsletters';
const NOTICES = { id: 'notices', label: 'News, Notices & Bids', kind: 'list', count: 4 };
const EVERYONE = { id: 'all', label: 'All Active Subscribers', kind: 'list', count: 9 };
const DRAFT = {
  id: 5, slug: 'week-1', topic: 'notices', subject: 'This week', subtitle: '', window_start: '2026-01-01', window_end: '2026-01-07',
  sections: [], status: 'draft', archive_public: true, sent_at: null, recipient_count: 0,
};
const clerk = { permissions: ['newsletters.manage', 'notices.manage'] };
const admin = { permissions: ['*'] };

function show(me, lists) {
  serveApi(mockApi, {
    [`GET ${URL}/audiences`]: { lists, groups: [] },
    [`GET ${URL}/digests`]: { digests: [DRAFT] },
    [`POST ${URL}/send`]: { queued: true, recipient_count: 4 },
    [`PUT ${URL}/digests/5`]: DRAFT,
  });
  render(<NewslettersManagePage me={me} />);
}

beforeEach(() => {
  mockApi.mockReset();
  window.history.replaceState(null, '', '/app/newsletters-manage');
});

describe('who a newsletter goes to', () => {
  it('is only what staff chose, not a list they cannot see', async () => {
    show(clerk, [NOTICES]);
    fireEvent.click(await screen.findByRole('checkbox', { name: /News, Notices & Bids/ }));
    fireEvent.change(screen.getByLabelText(/^Subject/), { target: { value: 'Hello' } });
    fireEvent.change(screen.getByLabelText(/^Message/), { target: { value: 'News' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send Email' }));
    await waitFor(() => expect(sentBodies(mockApi, 'POST', `${URL}/send`)).toHaveLength(1));
    expect(sentBodies(mockApi, 'POST', `${URL}/send`)[0].audiences).toEqual(['notices']);
  });

  it('is nobody until an administrator chooses', async () => {
    show(admin, [EVERYONE, NOTICES]);
    expect(await screen.findByRole('checkbox', { name: /All Active Subscribers/ })).not.toBeChecked();
  });

  it('never becomes everyone when a draft is saved with no list', async () => {
    show(clerk, [NOTICES]);
    fireEvent.click(await screen.findByRole('tab', { name: /Weekly Digests/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Draft' }));
    for (const box of screen.getAllByRole('checkbox', { name: /News, Notices & Bids/ })) if (box.checked) fireEvent.click(box);
    fireEvent.click(screen.getByRole('button', { name: 'Save Draft' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Select at least one mailing list');
    expect(apiCalls(mockApi, 'PUT', `${URL}/digests/5`)).toHaveLength(0);
  });
});

describe('importing subscribers', () => {
  it.each([['an administrator', admin, true], ['other staff', clerk, false]])('is offered to %s: %s', async (_who, me, offered) => {
    show(me, [NOTICES]);
    await screen.findByRole('checkbox', { name: /News, Notices & Bids/ });
    expect(Boolean(screen.queryByRole('tab', { name: 'Import CSV' }))).toBe(offered);
  });
});
