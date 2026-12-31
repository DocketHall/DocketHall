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

import { formPayload } from '../../../../core/formFields.js';

import type { BoardSeat, CityLocation, CommunityResource, DirectoryContact, Faq } from '../../types.js';

/** A record as its form holds it: a number field is text while it is typed. */
type Draft<T> = Omit<T, 'id' | 'created_at' | 'sort_order'> & { sort_order: number | string };
export type ContactDraft = Draft<DirectoryContact>;
export type FaqDraft = Draft<Faq>;
export type ResourceDraft = Draft<CommunityResource>;
export type BoardDraft = Draft<BoardSeat>;
export type LocationDraft = Omit<Draft<CityLocation>, 'latitude' | 'longitude'> & {
  latitude: number | string | null;
  longitude: number | string | null;
};

export const DIRECTORY_TABS = ['contacts', 'resources', 'boards', 'locations', 'faqs'];

export const EMPTY_CONTACT: ContactDraft = {
  name: '',
  title_role: '',
  department: '',
  email: '',
  phone: '',
  office_hours: '',
  notes: '',
  is_elected: false,
  sort_order: 0,
  is_public: true,
};

export const EMPTY_FAQ: FaqDraft = {
  question: '',
  answer: '',
  category: 'General',
  sort_order: 0,
  is_public: true,
};

export const EMPTY_RESOURCE: ResourceDraft = {
  name: '',
  category: 'Local Business',
  description: '',
  address: '',
  phone: '',
  email: '',
  website_url: '',
  hours: '',
  is_featured: false,
  sort_order: 0,
  is_public: true,
};

export const RESOURCE_CATEGORIES = [
  'Local Business',
  'Nonprofit & Civic',
  'Utilities & Emergency',
  'Healthcare & Senior Services',
  'Schools & Youth',
  'Parks & Recreation',
  'Dining & Hospitality',
  'Other',
];

export const EMPTY_BOARD: BoardDraft = {
  board_name: 'Planning Commission',
  seat_name: '',
  member_name: '',
  email: '',
  term_start: '',
  term_end: '',
  is_vacant: false,
  is_public: true,
  sort_order: 0,
  notes: '',
};

export const EMPTY_LOCATION: LocationDraft = {
  name: '',
  category: 'Park & Trail',
  description: '',
  address: '',
  hours: '',
  phone: '',
  email: '',
  website_url: '',
  amenities: '',
  latitude: '',
  longitude: '',
  ada_accessible: false,
  sort_order: 0,
  is_public: true,
};

export const LOCATION_CATEGORIES = [
  'Park & Trail',
  'City Facility',
  'Recreation',
  'Public Safety',
  'Library & Culture',
  'Utility & Drop-off',
  'Other',
];

// Categories outside the usual list (imported or added another way) must stay selectable.
export const withCurrent = (options: string[], current: string) => (!current || options.includes(current) ? options : [current, ...options]);

export const toCoordinate = (text: number | string | null) => (text === '' ? null : Number(text));

export function locationPayload(values: LocationDraft | CityLocation) {
  const payload = formPayload(EMPTY_LOCATION, values);
  return { ...payload, latitude: toCoordinate(payload.latitude), longitude: toCoordinate(payload.longitude) };
}
