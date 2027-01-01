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
import type { SitePart } from '../../core/siteParts.js';

/** What the shared pages show of this module. See core/siteParts.js. */
export default {
  icons: {
    // Numbered spots laid out on a diagram, one of them taken.
    spots: {
      color: 'var(--cd-teal-700)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)',
      glyph: (
        <>
          <rect x="3" y="3" width="7" height="7" rx="1" />
          <rect x="14" y="3" width="7" height="7" rx="1" />
          <rect x="3" y="14" width="7" height="7" rx="1" />
          <rect x="14" y="14" width="7" height="7" rx="1" fill="currentColor" />
        </>
      ),
    },
  },
} satisfies SitePart;
