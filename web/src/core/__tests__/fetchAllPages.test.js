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

import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fetchAllPages } from '../fetchAllPages.js';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

describe('fetchAllPages', () => {
  beforeEach(() => { mockApi.mockReset(); });

  it('loads every page and drops repeated rows', async () => {
    const all = Array.from({ length: 501 }, (_, i) => ({ id: i }));
    mockApi.mockImplementation(async (path) => (path.endsWith('offset=0') ? all.slice(0, 500) : [all[499], all[500]]));
    expect(await fetchAllPages('/api/permits?status=')).toHaveLength(501);
    expect(mockApi.mock.calls[1][0]).toBe('/api/permits?status=&limit=500&offset=500');
  });

  it('can ask for the first page by the path alone', async () => {
    mockApi.mockResolvedValue([{ id: 1 }]);
    expect(await fetchAllPages('/api/users', { firstPageBare: true })).toHaveLength(1);
    expect(mockApi.mock.calls).toEqual([['/api/users']]);
  });
});
