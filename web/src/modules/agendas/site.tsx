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
import type { RequireAuth } from './public/useCommentDraft.js';

interface TabContext {
  me?: UserPayload | null;
  slug?: string;
  onSelect?: (slug: string) => void;
  onRequireAuth?: RequireAuth;
}

const AgendasPublicTab = lazy(() => import('./AgendasPublicTab.jsx'));

/** What the shared pages show of this module. See core/siteParts.js. */
export default {
  icons: {
    agendas: {
      color: 'var(--cd-blue-600)', bg: 'var(--cd-blue-50)', border: 'var(--cd-blue-200)',
      glyph: (
        <>
          <rect x="3" y="4" width="18" height="18" rx="2" />
          <path d="M16 2v4M8 2v4M3 10h18M8 14h8M8 18h5" />
        </>
      ),
    },
  },
  sectionIcons: { 'preferences-agenda': 'settings', 'finalized-agendas': 'agendas', 'agendas/queue': 'audit' },
  actionLabels: { agendas: 'Agendas' },
  tabs: [
    {
      id: 'agendas',
      opensItems: true,
      order: 10,
      label: 'Meeting Agendas & Minutes',
      description: 'Browse finalized meeting agendas, full packets, and approved minutes.',
      actionLabel: 'Browse Agendas →',
      category: 'meetings',
      launcher: { order: 30, label: 'Agendas' },
      hero: { order: 40, label: 'View Agendas' },
      Page: AgendasPublicTab,
      props: ({ me, slug, onSelect, onRequireAuth }: TabContext) => ({ me, onRequireAuth, initialItemId: slug, onItemChange: onSelect }),
    },
  ],
  footer: [
    { column: 'City Government', order: 10, label: 'Agendas & Minutes', tab: 'agendas' },
  ],
};
