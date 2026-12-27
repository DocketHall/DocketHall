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

import React, { lazy } from 'react';
import type { UserPayload } from '../../core/types.js';

const GalleryPublicTab = lazy(() => import('./GalleryPublicTab.jsx'));

/** What the shared pages show of this module. See core/siteParts.js. */
export default {
  icons: {
    gallery: {
      color: 'var(--cd-purple-600)', bg: 'var(--cd-purple-50)', border: 'var(--cd-purple-200)',
      glyph: (
        <>
          <rect x="3" y="3" width="18" height="18" rx="2" />
          <circle cx="9" cy="9" r="2" />
          <path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21" />
        </>
      ),
    },
  },
  sectionIcons: { 'gallery-manage': 'gallery' },
  tabs: [
    {
      id: 'gallery',
      opensItems: true,
      order: 100,
      label: 'Photo Gallery',
      description: 'Browse municipal event albums, parks, facilities, and community photo slideshows.',
      actionLabel: 'View Photos →',
      category: 'city_info',
      Page: GalleryPublicTab,
      props: ({ me, slug, onSelect }: { me?: UserPayload | null; slug?: string; onSelect?: (slug: string) => void }) => (
        { me, initialAlbumSlug: slug, onSlugChange: onSelect }
      ),
    },
  ],
  footer: [
    { column: 'News & Community', order: 30, label: 'Photo Gallery', tab: 'gallery' },
  ],
};
