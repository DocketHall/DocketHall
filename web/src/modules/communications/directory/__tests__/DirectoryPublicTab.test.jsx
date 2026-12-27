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
import DirectoryPublicTab from '../DirectoryPublicTab.jsx';
import site from '../../site.jsx';
import { reply, serveFetch } from '../../../../test/fetch.js';

const FAQ = { id: 1, question: 'When is trash day?', answer: 'Monday.', category: 'Trash' };
const serve = (faqs, found = faqs) => serveFetch({
  'GET /api/directory/public': () => reply({ faqs }),
  'GET /api/directory/public?q=zzz': () => reply({ faqs: found }),
});

afterEach(() => vi.unstubAllGlobals());

it('does not mention FAQs while the city has none', async () => {
  serve([]);
  render(<DirectoryPublicTab />);
  expect(await screen.findByText('Nothing is published here yet.')).toBeInTheDocument();
  expect(document.body).not.toHaveTextContent('FAQ');
  expect(screen.getByRole('textbox', { name: 'Search contacts, businesses, or resources' })).toBeInTheDocument();
});

it('offers FAQs once the city has some, and still while a search finds none', async () => {
  serve([FAQ], []);
  render(<DirectoryPublicTab features={{ resources: false }} />);
  expect(await screen.findByRole('button', { name: 'FAQs (1)' })).toBeInTheDocument();
  expect(screen.getByText(/Common questions are answered under FAQs/)).toBeInTheDocument();
  fireEvent.change(screen.getByRole('textbox', { name: 'Search contacts or FAQs' }), { target: { value: 'zzz' } });
  expect(await screen.findByRole('button', { name: 'FAQs (0)' })).toBeInTheDocument();
  expect(screen.getByText('No directory entries match your search.')).toBeInTheDocument();
});

it('answers a link to FAQs when there are none', async () => {
  serve([]);
  render(<DirectoryPublicTab initialItemId="faqs" />);
  expect(await screen.findByText('Nothing is published here yet.')).toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole('button', { name: 'FAQs (0)' })).toHaveAttribute('aria-pressed', 'true'));
});

it('does not promise FAQs on the home page or in the menu', () => {
  const tab = site.tabs.find((t) => t.id === 'directory');
  for (const words of [tab, tab.wording({ communications: { resources: false } })]) {
    expect(`${words.label} ${words.description}`).not.toContain('FAQ');
  }
});

it('says so when the address names a part it does not have, and still shows the directory', async () => {
  serve([FAQ]);
  render(<DirectoryPublicTab initialItemId="none" />);
  expect(await screen.findByText('That part of the directory was not found.')).toBeInTheDocument();
  expect(await screen.findByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'true');
});

it('knows its own parts', async () => {
  serve([FAQ]);
  render(<DirectoryPublicTab initialItemId="resources" />);
  await screen.findByRole('button', { name: 'FAQs (1)' });
  expect(screen.queryByText(/was not found/)).toBeNull();
});
