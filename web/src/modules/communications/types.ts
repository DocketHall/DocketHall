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
  help_text?: string;
  /** The rows of an impervious-surface table. */
  rows?: string[];
}

export type FormKind = 'form' | 'poll';

/** A form as GET /api/forms sends it to staff. */
export interface CityForm {
  id: number;
  slug: string;
  title: string;
  form_kind: FormKind;
  description: string;
  fields: FormField[];
  allow_anonymous: boolean;
  show_poll_results: boolean;
  closes_at: string | null;
  is_public: boolean;
  /** Past its closing date. Staff list only. */
  is_closed?: boolean;
  sort_order: number;
  forward_emails: string;
  submission_count: number;
  poll_results: PollResults | null;
  created_by: string;
  created_at: string;
  updated_at: string;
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

export type SubmissionStatus = 'new' | 'reviewed' | 'archived';

export interface FormSubmission {
  id: number;
  form_id: number;
  submitter_name: string;
  submitter_email: string;
  submitter_phone: string;
  responses: Record<string, FormAnswer>;
  status: SubmissionStatus;
  staff_notes: string;
  created_at: string;
  /** Empty when the answer is not to be forwarded. */
  forward_status: '' | 'waiting' | 'sent' | 'not_sent';
}

/** A submission as its sender sees it in My Account. */
export interface OwnSubmission {
  id: number;
  form_id: number;
  form_title: string;
  form_kind: FormKind;
  status: SubmissionStatus;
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

/** The public directory leaves out staff notes, and the email addresses of board members. */
export type PublicContact = Omit<DirectoryContact, 'notes'>;
export type PublicBoardSeat = Omit<BoardSeat, 'email' | 'notes'>;

/** What GET /api/directory/public sends. */
export interface PublicDirectory {
  contacts: PublicContact[];
  faqs: Faq[];
  resources: CommunityResource[];
  boards: PublicBoardSeat[];
  locations: CityLocation[];
}

export type NoticeCategory = 'news' | 'public_notice' | 'bid' | 'job';

export interface Notice {
  id: number;
  title: string;
  category: NoticeCategory;
  summary: string;
  body: string;
  department: string;
  contact_info: string;
  attachment_url: string;
  attachment_alt: string;
  attachment_filename: string;
  attachment_size_bytes: number;
  created_at: string;
  updated_at: string;
  deadline_at: string | null;
  /** Public list only. */
  deadline_passed?: boolean;
  expires_at: string | null;
  publish_at: string;
  is_pinned: boolean;
  is_published: boolean;
  /** Staff routes only. */
  created_by?: string;
  /** Staff list only. */
  past_hide_date?: boolean;
  notify_subscribers?: boolean;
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
  notify_subscribers: boolean;
}

/** A job application or a bidder's registration. */
export interface NoticeResponse {
  id: number;
  notice_id: number;
  response_type: 'job_application' | 'bid_planholder';
  applicant_name: string;
  applicant_email: string;
  applicant_phone: string;
  organization: string;
  cover_note: string;
  created_at: string;
}

export interface CityPage {
  id: number;
  slug: string;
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
  /** Only there on a page that shows the accessibility test results. */
  shows_test_results?: boolean;
}

export interface PollResults {
  total_votes: number;
  /** Both are keyed by the form's own field keys. */
  tallies: Record<string, Record<string, number>>;
  labels: Record<string, string>;
}

/** A form or poll as the public site reads it. */
export interface PublicForm extends Pick<CityForm, 'id' | 'slug' | 'title' | 'form_kind' | 'description' | 'allow_anonymous' | 'show_poll_results' | 'closes_at' | 'poll_results'> {
  fields: CustomQuestion[];
}
