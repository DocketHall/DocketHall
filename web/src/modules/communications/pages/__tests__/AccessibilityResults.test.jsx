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
import { fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PagesPublicTab } from '../../PagesAndFormsPublicTabs.jsx';
import { reply, stubFetch } from '../../../../test/fetch.js';

const RESULTS = '/api/pages/public/accessibility-results';
const page = { id: 1, slug: 'accessibility-statement', title: 'Accessibility Statement', body: 'Our goal.', category: 'Legal' };
const criteria = [
  { id: '1.1.1', title: 'Non-text Content', level: 'A', new_in_2_2: false, result: 'Passed', tested: ['in a browser'], places: 115, note: '' },
  { id: '1.2.4', title: 'Captions (Live)', level: 'AA', new_in_2_2: false, result: 'Does not apply', tested: [], places: 0, note: 'Nothing is live.' },
  { id: '2.5.8', title: 'Target Size (Minimum)', level: 'AA', new_in_2_2: true, result: 'Did not pass', tested: ['in a browser'], places: 1, note: 'One button is small.' },
];
const open = (routes) => {
  const fetchMock = stubFetch(routes);
  render(<PagesPublicTab initialItemId="accessibility-statement" />);
  return fetchMock;
};

describe('the accessibility test results under the statement', () => {
  afterEach(() => { vi.unstubAllGlobals(); });

  it('lists every criterion with its result in words', async () => {
    open({ '/api/pages/public': { pages: [{ ...page, shows_test_results: true }], quick_links: [] }, [RESULTS]: { tested_on: 'December 24, 2026', criteria } });
    const table = await screen.findByRole('table', { name: 'Test Results for Each WCAG Criterion' });
    const rows = within(table).getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell').map((c) => c.textContent.trim()));
    expect(rows).toEqual([
      ['1.1.1 Non-text Content', 'A', 'Passed', 'In a browser, on 115 pages and tasks.'],
      ['1.2.4 Captions (Live)', 'AA', 'Does not apply', 'Nothing is live.'],
      ['2.5.8 Target Size (Minimum) (new in WCAG 2.2)', 'AA', 'Did not pass', 'In a browser, on 1 page or task. One button is small.'],
    ]);
  });

  it('shows none on a statement that does not ask for them', async () => {
    const fetchMock = open({ '/api/pages/public': { pages: [page], quick_links: [] } });
    expect(await screen.findByText('Our goal.')).toBeInTheDocument();
    expect(screen.queryByText('Test Results for Each WCAG Criterion')).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('accessibility-results'))).toBe(false);
  });

  it('says when they cannot be loaded, and tries again', async () => {
    const routes = { '/api/pages/public': { pages: [{ ...page, shows_test_results: true }], quick_links: [] }, [RESULTS]: () => reply({ detail: 'Busy' }, 503) };
    open(routes);
    expect(await screen.findByText(/test results could not be loaded: Busy/)).toBeInTheDocument();
    routes[RESULTS] = { tested_on: 'December 24, 2026', criteria };
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('cell', { name: '1.1.1 Non-text Content' })).toBeInTheDocument();
  });
});
