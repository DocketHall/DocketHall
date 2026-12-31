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
import { api } from '../../core/api.js';
import type { CouncilSubmissionDetailOut } from '../../core/apiTypes/index.js';

const AgendasListPage = React.lazy(() => import('./AgendasListPage.jsx'));
const AgendaDetailPage = React.lazy(() => import('./AgendaDetailPage.jsx'));
const AgendaPrefsPage = React.lazy(() => import('./AgendaPrefsPage.jsx'));
const CouncilPage = React.lazy(() => import('./CouncilPage.jsx'));
const FinalizedAgendasPage = React.lazy(() => import('./FinalizedAgendasPage.jsx'));

const agendasModule = {
  id: 'agendas',
  menuEntries: { backlog: 'agendas', preferences: 'preferences-agenda' },
  advancedSections: ['preferences-agenda'],
  featurePages: [[/^(council|agendas\/queue\/propose)$/, 'council_submissions']],
  badges: [{
    name: 'council_submissions',
    permission: 'agendas.manage',
    count: () => api<CouncilSubmissionDetailOut[]>('/api/agendas/council/submissions').then((waiting) => waiting.length),
  }],
  prefNavItems: [
    { section: 'preferences-agenda', label: 'Agenda Preferences', permission: 'agendas.manage' },
  ],
  routes: [
    {
      match: (hash: string) => {
        const m = hash.match(/^agendas\/(\d+)(?:\/(contents|live|minutes))?$/);
        return m ? { agendaId: Number(m[1]), tab: m[2] || 'edit' } : null;
      },
      permission: 'agendas.manage',
      component: AgendaDetailPage,
    },
    {
      match: (hash: string) => {
        if (hash === 'agendas') return {};
        if (hash === 'agendas/queue/add') return { initialTab: 'queue' };
        const m = hash.match(/^agendas\/(agendas|queue|create)$/);
        return m ? { initialTab: m[1] } : null;
      },
      permission: 'agendas.manage',
      component: AgendasListPage,
    },
    {
      // The members' form, for staff who enter a proposal: it belongs to the staff menu.
      match: (hash: string) => (hash === 'agendas/queue/propose' ? { staffView: true } : null),
      permission: 'agendas.manage',
      component: CouncilPage,
    },
    {
      match: (hash: string) => (hash === 'backlog' || hash === 'backlog/add' ? { initialTab: 'queue' } : null),
      permission: 'agendas.manage',
      component: AgendasListPage,
    },
    {
      match: (hash: string) => {
        if (hash === 'preferences-agenda' || hash === 'preferences') return {};
        const m = hash.match(/^(?:preferences-agenda|preferences)\/([^/?#]+)$/);
        return m ? { initialTab: m[1] } : null;
      },
      permission: 'agendas.manage',
      component: AgendaPrefsPage,
    },
    {
      match: (hash: string) => (hash === 'finalized-agendas' ? {} : null),
      permission: 'agendas.view',
      component: FinalizedAgendasPage,
    },
    {
      match: (hash: string) => (hash === 'council' ? {} : null),
      permission: 'agendas.submit',
      component: CouncilPage,
    },
  ],
};

export default agendasModule;
