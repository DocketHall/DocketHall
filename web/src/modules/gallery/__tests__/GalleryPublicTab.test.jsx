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
import GalleryPublicTab from '../GalleryPublicTab.jsx';

const album = (id, title) => ({ id, slug: `a${id}`, title, photo_count: 1, is_public: true, allow_likes: true });

describe('GalleryPublicTab', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('says when albums or an album cannot be loaded', async () => {
    let ok = false;
    vi.stubGlobal('fetch', vi.fn(async (url) => {
      if (!ok || url.endsWith('/a1')) return { ok: false, status: 503, json: async () => ({ detail: 'Busy' }) };
      return { ok: true, status: 200, json: async () => [album(1, 'Parks')] };
    }));
    render(<GalleryPublicTab />);
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Busy');
    ok = true;
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    fireEvent.click(await screen.findByRole('button', { name: /Open Album: Parks/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('This album could not be loaded');
  });
});
