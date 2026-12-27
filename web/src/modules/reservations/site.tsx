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
import { addsRentals } from './moduleRentals.js';

const ReservePublicTab = lazy(() => import('./ReservePublicTab.jsx'));

/** What the shared pages show of this module. See core/siteParts.js. */
export default {
  icons: {
    reserve: {
      color: 'var(--cd-teal-700)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)',
      glyph: (
        <>
          <path d="M3 7h18v3a2 2 0 0 0 0 4v3H3v-3a2 2 0 0 0 0-4z" />
          <path d="M15 7v10" strokeDasharray="2 2" />
        </>
      ),
    },
  },
  sectionIcons: { reservations: 'reserve', 'calendar-manage/reservations': 'reserve' },
  switchesWhenOff: { reservations: false, programs: false },
  tabs: [
    {
      id: 'reserve',
      opensItems: true,
      order: 70,
      label: 'Reservations & Rentals',
      description: 'See what the city rents and offers, and book it online.',
      actionLabel: 'Browse Reservations →',
      category: 'services',
      launcher: { order: 70, label: 'Rentals' },
      card: 'reservations',
      // Each thing that can be reserved is a page with its own heading.
      headsOwnItems: true,
      // Other modules add rentals to this page, so it can be on without this module.
      on: (enabled: string[], features?: Record<string, Record<string, boolean>>) => (
        (enabled.includes('reservations') && ['reservations', 'programs'].some((k) => features?.reservations?.[k] !== false))
        || enabled.some(addsRentals)
      ),
      Page: ReservePublicTab,
      props: ({ me, slug, onSelect, enabledModules, switches, setReserveTitle }: {
        me: unknown;
        slug: string;
        onSelect: (slug: string) => void;
        enabledModules: string[];
        switches: Record<string, Record<string, boolean>>;
        setReserveTitle: (title: string) => void;
      }) => (
        { me, slug, onSelect, features: switches.reservations, modules: enabledModules, onTitle: setReserveTitle }
      ),
    },
  ],
  footer: [
    { column: 'City Services', order: 30, label: 'Reservations & Rentals', tab: 'reserve' },
  ],
};
