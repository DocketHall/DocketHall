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
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { expectNumbersToMatchRows } from '../../test/filters.js';
import ActionGavel from '../ActionGavel.jsx';
import ActionItemsPage from '../ActionItemsPage.jsx';
import { forgetOtherUsers } from '../session.js';
import { ToastProvider } from '../toast.jsx';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const item = (key, severity = 'standard') => ({ key, title: `Item ${key}`, category: 'permits', badge: 'B', severity, route: '#x' });
const me = { id: 1, username: 'clerk' };

function serve(items, more = false) {
  mockApi.mockImplementation(async (path) => (path === '/api/notifications/pending' ? { items, at_least: more } : { ok: true }));
}

const both = () => render(<ToastProvider><ActionGavel me={me} /><main><ActionItemsPage me={me} /></main></ToastProvider>);

afterEach(() => mockApi.mockReset());

it('drops an item from the page and the header together', async () => {
  serve([item('a'), item('b')]);
  both();
  fireEvent.click(await screen.findByRole('button', { name: 'Action items, 2 pending' }));
  const panel = screen.getByRole('dialog', { name: 'Pending action items' });
  fireEvent.click(within(panel).getByRole('button', { name: 'Resolve Item a' }));
  fireEvent.click(within(await screen.findByRole('dialog', { name: 'Resolve this action item?' })).getByRole('button', { name: 'Resolve' }));
  await waitFor(() => expect(screen.queryByText('Item a')).not.toBeInTheDocument());
  expect(within(screen.getByRole('main')).getByText('Item b')).toBeInTheDocument();
  expect(screen.getByRole('main')).toHaveTextContent('1 pending action item.');
  expect(screen.getByRole('button', { name: 'Action items, 1 pending' })).toBeInTheDocument();
});

it('does not bring a resolved item back from an answer that was already on its way', async () => {
  serve([item('a'), item('b')]);
  both();
  await screen.findByRole('button', { name: 'Action items, 2 pending' });
  let answer;
  mockApi.mockImplementation((path) => (path === '/api/notifications/pending' ? new Promise((resolve) => { answer = resolve; }) : Promise.resolve({ ok: true })));
  fireEvent(window, new Event('focus'));
  fireEvent.click(screen.getByRole('button', { name: 'Resolve Item a' }));
  fireEvent.click(within(await screen.findByRole('dialog', { name: 'Resolve this action item?' })).getByRole('button', { name: 'Resolve' }));
  await screen.findByRole('button', { name: 'Action items, 1 pending' });
  await act(async () => answer({ items: [item('a'), item('b')] }));
  expect(screen.getByRole('button', { name: 'Action items, 1 pending' })).toBeInTheDocument();
});

it('says "at least" when the server did not read them all', async () => {
  serve([item('a'), item('b')], true);
  both();
  expect(await screen.findByRole('button', { name: 'Action items, at least 2 pending' })).toHaveTextContent('2+');
  expect(screen.getByRole('main')).toHaveTextContent('At least 2 pending action items.');
});

it('does not say "all caught up" when the items could not be read', async () => {
  mockApi.mockRejectedValue(new Error('No connection'));
  render(<ToastProvider><ActionItemsPage me={me} /></ToastProvider>);
  expect(await screen.findByRole('alert')).toHaveTextContent('No connection');
  expect(screen.queryByText(/caught up/i)).not.toBeInTheDocument();
  serve([item('a')]);
  fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
  expect(await screen.findByText('Item a')).toBeInTheDocument();
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
});

it('keeps what it has when a refresh in the background fails', async () => {
  serve([item('a')]);
  both();
  await screen.findByRole('button', { name: 'Action items, 1 pending' });
  mockApi.mockRejectedValue(new Error('No connection'));
  await act(async () => { fireEvent(window, new Event('focus')); });
  expect(screen.getByText('Item a')).toBeInTheDocument();
  expect(screen.queryByText('No connection')).not.toBeInTheDocument();
});

it('shows nothing of one person to the next', async () => {
  serve([item('a')]);
  forgetOtherUsers(me);
  const { rerender } = render(<ToastProvider><ActionItemsPage me={me} /></ToastProvider>);
  await screen.findByText('Item a');
  mockApi.mockImplementation(() => new Promise(() => {}));
  act(() => forgetOtherUsers({ id: 2 }));
  rerender(<ToastProvider><ActionItemsPage me={{ id: 2 }} /></ToastProvider>);
  await waitFor(() => expect(screen.queryByText('Item a')).not.toBeInTheDocument());
});

it('shows as many items as each filter says, with a search or without', async () => {
  serve([
    item('a', 'urgent'), item('b'), { ...item('c'), category: 'agendas' }, { ...item('d', 'urgent'), category: 'agendas', title: 'Other' },
    { ...item('e'), category: 'residency' },
  ]);
  render(<ToastProvider><ActionItemsPage me={me} /></ToastProvider>);
  await screen.findByText('Item a');
  const shown = () => screen.queryAllByRole('button', { name: /^Resolve (?!All)/ }).length;
  const group = (name) => screen.getByRole('group', { name });
  await expectNumbersToMatchRows(group('Severity'), shown);
  await expectNumbersToMatchRows(group('Category'), shown);
  fireEvent.click(within(group('Severity')).getByRole('button', { name: /Urgent/ }));
  await expectNumbersToMatchRows(group('Category'), shown);
  fireEvent.click(within(group('Category')).getByRole('button', { name: /All/ }));
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'item' } });
  await expectNumbersToMatchRows(group('Severity'), shown);
});

it('resolves a long list in one request, so that the server asks once', async () => {
  serve(Array.from({ length: 230 }, (_, i) => item(`k${i}`)));
  render(<ToastProvider><ActionItemsPage me={me} /></ToastProvider>);
  fireEvent.click(await screen.findByRole('button', { name: 'Resolve All' }));
  await screen.findByText('All caught up!');
  const sizes = mockApi.mock.calls.filter(([path]) => path.endsWith('/resolve-all')).map(([, o]) => JSON.parse(o.body).item_keys.length);
  expect(sizes).toEqual([230]);
});
