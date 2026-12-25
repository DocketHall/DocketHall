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

/** The shapes of the data the communications API sends. */

import type { CustomQuestion } from '../../core/componentTypes.js';

/** One question of a form or poll. */
export interface FormField {
  key?: string;
  label?: string;
  type?: string;
  section?: string;
  required?: boolean;
  options?: string[];
  not_before?: string;
}

export interface CityForm {
  id: number;
  title: string;
  form_kind: string;
  description: string;
  fields: FormField[];
  allow_anonymous: boolean;
  show_poll_results: boolean;
  closes_at: string | null;
  is_public: boolean;
  sort_order: number;
  forward_emails: string;
  submission_count?: number;
}

/** A form as the editor holds it. */
export interface FormDraft {
  title: string;
  form_kind: string;
  description: string;
  allow_anonymous: boolean;
  show_poll_results: boolean;
  closes_at: string;
  is_public: boolean;
  sort_order: number;
  forward_emails: string;
  fields: FormField[];
}

export type FormAnswer = string | number | boolean | null | { answer?: string; explanation?: string };

export interface FormSubmission {
  id: number;
  submitter_name: string;
  submitter_email: string;
  responses: Record<string, FormAnswer>;
  status: string;
  staff_notes: string;
  created_at: string;
  forward_status: string;
}

/** A submission as its sender sees it in My Account. */
export interface OwnSubmission {
  id: number;
  form_title: string;
  form_kind: string;
  status: string;
  created_at: string;
}

export interface DirectoryContact {
  id: number;
  name: string;
  title_role: string;
  department: string;
  email: string;
  phone: string;
  office_hours: string;
  notes: string;
  is_elected: boolean;
  sort_order: number;
  is_public: boolean;
}

export interface Faq {
  id: number;
  question: string;
  answer: string;
  category: string;
  sort_order: number;
  is_public: boolean;
}

export interface CommunityResource {
  id: number;
  name: string;
  category: string;
  description: string;
  address: string;
  phone: string;
  email: string;
  website_url: string;
  hours: string;
  is_featured: boolean;
  sort_order: number;
  is_public: boolean;
}

export interface BoardSeat {
  id: number;
  board_name: string;
  seat_name: string;
  member_name: string;
  email: string;
  term_start: string;
  term_end: string;
  is_vacant: boolean;
  is_public: boolean;
  sort_order: number;
  notes: string;
}

export interface CityLocation {
  id: number;
  name: string;
  category: string;
  description: string;
  address: string;
  hours: string;
  phone: string;
  email: string;
  website_url: string;
  amenities: string;
  ada_accessible: boolean;
  latitude: number | null;
  longitude: number | null;
  sort_order: number;
  is_public: boolean;
}

/** What GET /api/directory/public sends. */
export interface PublicDirectory {
  contacts: DirectoryContact[];
  faqs: Faq[];
  resources: CommunityResource[];
  boards: BoardSeat[];
  locations: CityLocation[];
}

export interface Notice {
  id: number;
  title: string;
  category: string;
  summary: string;
  body: string;
  department: string;
  contact_info: string;
  attachment_url: string;
  attachment_alt: string;
  attachment_filename?: string;
  attachment_size_bytes?: number;
  updated_at?: string | null;
  deadline_at: string | null;
  expires_at: string | null;
  publish_at: string;
  is_pinned: boolean;
  is_published: boolean;
}

/** A post as the editor holds it. */
export interface NoticeDraft {
  title: string;
  category: string;
  summary: string;
  body: string;
  department: string;
  contact_info: string;
  attachment_url: string;
  attachment_alt: string;
  deadline_at: string;
  expires_at: string;
  is_pinned: boolean;
  is_published: boolean;
}

/** A job application or a bidder's registration. */
export interface NoticeResponse {
  id: number;
  applicant_name: string;
  applicant_email: string;
  applicant_phone: string;
  organization: string;
  cover_note: string;
  created_at: string;
}

export interface CityPage {
  id: number;
  title: string;
  category: string;
  summary: string;
  body: string;
  sort_order: number;
  is_public: boolean;
}

export interface QuickLink {
  id: number;
  label: string;
  description: string;
  url: string;
  sort_order: number;
  is_public: boolean;
}

/** An info page as the public site reads it. */
export interface PublicPage extends CityPage {
  slug?: string | null;
  shows_test_results?: boolean;
}

export interface PollResults {
  total_votes: number;
  /** Both are keyed by the form's own field keys. */
  tallies?: Record<string, Record<string, number>>;
  labels?: Record<string, string>;
}

/** A form or poll as the public site reads it. */
export interface PublicForm extends Pick<CityForm, 'id' | 'title' | 'form_kind' | 'description' | 'allow_anonymous' | 'show_poll_results'> {
  fields: CustomQuestion[];
  poll_results?: PollResults | null;
}
