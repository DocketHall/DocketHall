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
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { setSectionTitle } from '../../core/pageTitle.js';
import HelpPublicTab from '../HelpPublicTab.jsx';

const guide = { slug: 'pay', title: 'Pay a bill', category: 'General', audience: 'all', sort_order: 0, is_published: true };

afterEach(() => { vi.unstubAllGlobals(); });

it('links only to the guides a visitor can open', async () => {
  window.history.replaceState(null, '', '/help/pay');
  const guides = [
    { ...guide, body: 'See [permits](permits.md) or [contact us](contact.md#hours).' },
    { ...guide, slug: 'contact', title: 'Contact', body: '## Hours' },
  ];
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(guides), { headers: { 'Content-Type': 'application/json' } })));
  render(<HelpPublicTab />);
  expect(await screen.findByText(/See permits or/)).toBeInTheDocument();
  expect(screen.queryByRole('link', { name: 'permits' })).toBeNull();
  expect(screen.getByRole('link', { name: 'contact us' })).toBeInTheDocument();
});

it('focuses and titles a guide when it opens, and returns to its link with Back', async () => {
  window.history.replaceState(null, '', '/help');
  setSectionTitle('Help', 'Springfield');
  const guides = [{ ...guide, body: 'Pay online.' }, { ...guide, slug: 'contact', title: 'Contact', body: 'Call us.' }];
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(guides), { headers: { 'Content-Type': 'application/json' } })));
  render(<HelpPublicTab />);
  const link = await screen.findByRole('link', { name: 'Contact' });
  link.focus();
  fireEvent.click(link);
  await waitFor(() => expect(screen.getByRole('heading', { name: 'Contact' })).toHaveFocus());
  expect(document.title).toBe('Contact — Help — Springfield');

  act(() => {
    window.history.replaceState(null, '', '/help');
    window.dispatchEvent(new PopStateEvent('popstate'));
  });
  await waitFor(() => expect(screen.getByRole('link', { name: 'Contact' })).toHaveFocus());
  expect(document.title).toBe('Help — Springfield');
});

it('announces the number of guides once typing stops', async () => {
  window.history.replaceState(null, '', '/help');
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify([{ ...guide, body: 'Pay online.' }]), { headers: { 'Content-Type': 'application/json' } })));
  render(<HelpPublicTab />);
  fireEvent.change(await screen.findByLabelText('Search help'), { target: { value: 'pay' } });
  const region = document.getElementById('cd-announcer-polite');
  expect(region).toHaveTextContent('');
  await waitFor(() => expect(region).toHaveTextContent('1 guide found'), { timeout: 2000 });
});
