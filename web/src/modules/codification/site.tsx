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
import type { BrandingPayload, UserPayload } from '../../core/types.js';

const CodePublicTab = lazy(() => import('./CodePublicTab.jsx'));

/** What the shared pages show of this module. See core/siteParts.js. */
export default {
  icons: {
    codification: {
      color: 'var(--cd-violet-600)', bg: 'var(--cd-violet-50)', border: 'var(--cd-violet-200)',
      glyph: (
        <>
          <path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z" />
          <path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z" />
        </>
      ),
    },
  },
  sectionIcons: { 'codification-admin': 'codification' },
  tabs: [
    {
      id: 'codification',
      aliases: ['code'],
      opensItems: true,
      order: 30,
      label: 'City Code',
      description: 'Search municipal code chapters, read ordinances, and download official section PDFs.',
      actionLabel: 'Search City Code →',
      category: 'meetings',
      launcher: { order: 40, label: 'City Code', href: '/codification' },
      hero: { order: 50, label: 'City Code' },
      Page: CodePublicTab,
      props: ({ branding, slug, me }: { branding?: BrandingPayload; slug?: string; me?: UserPayload | null }) => (
        { branding, initialSection: slug, me }
      ),
    },
  ],
  footer: [
    { column: 'City Government', order: 20, label: 'City Code', tab: 'codification', href: '/codification', always: true },
  ],
};
