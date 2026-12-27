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

const CalendarPublicTab = lazy(() => import('./CalendarPublicTab.jsx'));

/** What the shared pages show of this module. See core/siteParts.js. */
export default {
  icons: {
    calendar: {
      color: 'var(--cd-sky-600)', bg: 'var(--cd-sky-50)', border: 'var(--cd-sky-200)',
      glyph: (
        <>
          <rect x="3" y="4" width="18" height="18" rx="2" />
          <path d="M16 2v4M8 2v4M3 10h18" />
          <circle cx="12" cy="15" r="2" />
        </>
      ),
    },
  },
  sectionIcons: { 'preferences-calendar': 'settings', 'calendar-manage': 'calendar', 'calendar-manage/events': 'calendar' },
  actionLabels: { calendar: 'Calendar' },
  // The calendar's staff page is shared with Reservations.
  switchesWhenOff: { events: false },
  tabs: [
    {
      id: 'calendar',
      order: 60,
      label: 'City Calendar',
      description: 'View upcoming meetings and city events.',
      actionLabel: 'View Calendar →',
      category: 'services',
      launcher: { order: 60, label: 'Calendar' },
      // Program confirmation emails sent before programs had their own pages point here.
      movedTo: (search: URLSearchParams) => (search.has('confirm_registration') && Number(search.get('program')) > 0
        ? { tab: 'reserve', slug: `program-${Number(search.get('program'))}` }
        : null),
      opensItems: true,
      Page: CalendarPublicTab,
      props: ({ me, slug, switches, tabAllowed, selectTab }: {
        me: unknown;
        slug: string;
        switches: Record<string, Record<string, boolean>>;
        tabAllowed: (tab: string) => boolean;
        selectTab: (tab: string) => void;
      }) => ({
        me,
        day: slug,
        features: { ...switches.calendar, ...switches.reservations },
        mode: 'calendar',
        onBrowseRentals: tabAllowed('reserve') ? () => selectTab('reserve') : null,
      }),
    },
  ],
  footer: [
    { column: 'News & Community', order: 40, label: 'City Calendar', tab: 'calendar' },
  ],
};
