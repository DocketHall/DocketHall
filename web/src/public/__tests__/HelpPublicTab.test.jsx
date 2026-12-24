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
import { afterEach, expect, it, vi } from 'vitest';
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
