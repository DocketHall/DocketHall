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
import type { Params } from 'react-router';
import type { CouncilSubmissionDetailOut } from '../../core/apiTypes/index.js';

const AgendasListPage = React.lazy(() => import('./AgendasListPage.jsx'));
const AgendaDetailPage = React.lazy(() => import('./AgendaDetailPage.jsx'));
const PublishPastMeetingsPage = React.lazy(() => import('./pastMeetings/PublishPastMeetingsPage.jsx'));
const ImportPastMeetingsPage = React.lazy(() => import('./pastMeetings/ImportPastMeetingsPage.jsx'));
const AgendaPrefsPage = React.lazy(() => import('./AgendaPrefsPage.jsx'));
const DecisionsPage = React.lazy(() => import('./DecisionsPage.jsx'));
const OrdinancesPage = React.lazy(() => import('./OrdinancesPage.jsx'));
const PacketNotesPage = React.lazy(() => import('./PacketNotesPage.jsx'));
const CouncilPage = React.lazy(() => import('./CouncilPage.jsx'));
const FinalizedAgendasPage = React.lazy(() => import('./FinalizedAgendasPage.jsx'));

const agendasModule = {
  id: 'agendas',
  advancedSections: ['preferences-agenda'],
  featurePages: [[/^(council|agendas\/queue\/propose)$/, 'council_submissions']],
  badges: [{
    name: 'council_submissions',
    permission: 'agendas.manage',
    address: '/api/agendas/council/submissions',
    count: (waiting: unknown) => (waiting as CouncilSubmissionDetailOut[]).length,
  }],
  prefNavItems: [
    { section: 'preferences-agenda', label: 'Agenda Preferences', permission: 'agendas.manage' },
  ],
  routes: [
    {
      path: ['agendas/:agendaId', 'agendas/:agendaId/contents', 'agendas/:agendaId/live', 'agendas/:agendaId/minutes'],
      permission: ['agendas.manage', 'agendas.own_boards'],
      component: AgendaDetailPage,
      props: ({ agendaId }: Params) => ({ agendaId: Number(agendaId) }),
    },
    // The members' form, for staff who enter a proposal: it belongs to the staff menu.
    { path: 'agendas/queue/propose', permission: 'agendas.manage', component: CouncilPage, props: { staffView: true } },
    { path: 'agendas/past-meetings', permission: 'agendas.manage', component: ImportPastMeetingsPage },
    { path: 'agendas/past-meetings/publish', permission: 'agendas.manage', component: PublishPastMeetingsPage },
    {
      path: ['agendas', 'agendas/agendas', 'agendas/create'],
      permission: ['agendas.manage', 'agendas.own_boards'],
      component: AgendasListPage,
    },
    {
      path: ['agendas/queue', 'agendas/queue/add'],
      permission: 'agendas.manage',
      component: AgendasListPage,
    },
    { path: 'agendas/decisions', permission: 'agendas.manage', component: DecisionsPage },
    { path: 'decisions', permission: 'agendas.view', component: DecisionsPage },
    { path: 'agendas/ordinances', permission: 'agendas.manage', component: OrdinancesPage },
    { path: 'backlog/*', movedTo: 'agendas/queue/*' },
    { path: 'preferences-agenda/:tab?', permission: 'agendas.manage', component: AgendaPrefsPage },
    { path: 'preferences/*', movedTo: 'preferences-agenda/*' },
    { path: 'finalized-agendas', permission: 'agendas.view', component: FinalizedAgendasPage },
    {
      path: 'finalized-agendas/:agendaId', permission: 'agendas.view', component: PacketNotesPage,
      props: ({ agendaId }: Params) => ({ agendaId: Number(agendaId) }),
    },
    { path: 'council', permission: 'agendas.submit', component: CouncilPage },
  ],
};

export default agendasModule;
