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
import { afterEach, expect, it, vi } from 'vitest';
import { api } from '../api.js';
import { publicFetch } from '../publicFetch.js';

afterEach(() => vi.unstubAllGlobals());

// The web server answers with a page of its own, not with JSON.
const turnedAway = () => vi.stubGlobal('fetch', vi.fn(async () => new Response('<html>413 Request Entity Too Large</html>', { status: 413 })));

it('says that a file the web server turned away is too large', async () => {
  turnedAway();
  await expect(api('/api/x', { method: 'POST' })).rejects.toThrow('The file is too large.');
  await expect(publicFetch('/api/x', { body: new FormData(), fallback: 'The photo was not accepted.' })).rejects.toThrow('The file is too large.');
});
