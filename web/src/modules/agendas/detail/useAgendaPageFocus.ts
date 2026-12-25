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

import { useEffect } from 'react';
import { usePageTitle } from '../../../core/pageTitle.js';
import { useViewFocus } from '../../../core/useViewFocus.js';
import { agendaReturn } from '../agendaReturn.js';
import type { Agenda } from '../types.js';

/** The agenda page's title, heading focus, and the row to focus on the way back to the list. */
export default function useAgendaPageFocus(agendaId: number, agenda: Agenda | null, tab: string) {
  const headingRef = useViewFocus(agendaId, { ready: Boolean(agenda), focusOnMount: true });
  const stageName = { edit: 'Build and Items', contents: 'Packet and Publish', live: 'Live Clerk Console', minutes: 'Minutes' }[tab as 'edit' | 'contents' | 'live' | 'minutes'] /* any other tab finds no name */ || 'Build and Items';
  usePageTitle(agenda ? `${stageName}: ${agenda.title}` : '');
  // Leaving for the list (button or browser Back) returns focus to this agenda's row.
  useEffect(() => () => {
    // The app routes by path (/app/agendas); the URL has already changed when this runs.
    if (/^\/app\/agendas(\/(agendas|queue|create))?\/?$/.test(window.location.pathname)) agendaReturn.id = agendaId;
  }, [agendaId]);
  return headingRef;
}
