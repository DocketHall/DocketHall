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

import { useRef } from 'react';
import { listOf, together } from '../../../../core/loaded.js';
import { useApi } from '../../../../core/useApi.js';
import type { DirectoryContactOut, FaqOut, LocationOut, ResourceOut, StaffBoardMemberOut } from '../../../../core/apiTypes/index.js';
import type { BoardSeat, CityLocation, CommunityResource, DirectoryContact, Faq } from '../../types.js';

const FAILED = { fallback: 'server error' };

/** The records as they were opened, one of each kind. */
interface Opened {
  contact?: DirectoryContact;
  faq?: Faq;
  resource?: CommunityResource;
  board?: BoardSeat;
  location?: CityLocation;
}

export function useDirectoryData(resourcesOn: boolean) {
  const contacts = useApi<DirectoryContactOut[]>('/api/directory/contacts', FAILED);
  const faqs = useApi<FaqOut[]>('/api/directory/faqs', FAILED);
  const resources = useApi<ResourceOut[]>(resourcesOn ? '/api/directory/resources' : null, FAILED);
  const boards = useApi<StaffBoardMemberOut[]>('/api/directory/boards', FAILED);
  const locations = useApi<LocationOut[]>('/api/directory/locations', FAILED);
  // The records as they were opened, so that saving sends only what was changed.
  const openedRef = useRef<Opened>({});

  const loadError = ([
    ['Staff & Council', contacts], ['FAQs', faqs], ['Local Business & Resources', resources],
    ['Boards & Commissions', boards], ['Locations & Parks', locations],
  ] as const).filter(([, list]) => list.error).map(([label, list]) => `${label} (${list.error})`).join(', ');

  return {
    openedRef, loadError, reload: together(contacts, faqs, resources, boards, locations).reload,
    contacts: listOf(contacts.data), faqs: listOf(faqs.data), resources: listOf(resources.data),
    boards: listOf(boards.data), locations: listOf(locations.data),
  };
}
