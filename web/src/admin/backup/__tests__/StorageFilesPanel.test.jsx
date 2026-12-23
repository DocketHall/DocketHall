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
import { jsonResponse, stubFetch } from '../../../test/fetch.js';
import StorageFilesPanel from '../StorageFilesPanel.jsx';

describe('purge choices', () => {
  it('does not offer a purge window the server refuses', async () => {
    stubFetch({ '/api/backup/storage': { summary: {}, items: [] } });
    const { container } = render(<StorageFilesPanel />);
    await waitFor(() => expect(container.querySelector('option')).toBeTruthy());
    expect(within(container).queryByRole('option', { name: /0h/ })).not.toBeInTheDocument();
  });
});

describe('purging', () => {
  let fetchSpy;

  beforeEach(() => { window.confirm = vi.fn(() => true); });

  afterEach(() => vi.restoreAllMocks());

  it('StorageFilesPanel sends valid JSON when purging orphans', async () => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      if (String(url).startsWith('/api/backup/storage?')) {
        return jsonResponse({
          summary: {
            total_count: 1, total_bytes: 120,
            referenced_count: 0, referenced_bytes: 0,
            orphaned_count: 1, orphaned_bytes: 120,
            recent_count: 0, recent_bytes: 0,
          },
          items: [{
            key: 'agendas/old.pdf',
            module: 'Agendas & Minutes',
            size_bytes: 120,
            last_modified: '2026-01-01T00:00:00Z',
            status: 'orphaned',
            references: [],
          }],
        });
      }
      if (url === '/api/backup/storage/purge-orphans') {
        return jsonResponse({ dry_run: true, count: 1, total_bytes: 120, deleted_count: 1, freed_bytes: 120 });
      }
      return jsonResponse({});
    });

    render(<StorageFilesPanel />);
    const purgeBtn = await screen.findByRole('button', { name: /Purge Orphaned \(1\)/i });
    fireEvent.click(purgeBtn);

    await waitFor(() => {
      const postCalls = fetchSpy.mock.calls.filter(([u]) => u === '/api/backup/storage/purge-orphans');
      expect(postCalls.length).toBeGreaterThanOrEqual(1);
      expect(typeof postCalls[0][1].body).toBe('string');
      expect(JSON.parse(postCalls[0][1].body)).toMatchObject({ dry_run: true });
    });
  });
});
