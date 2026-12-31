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
import type {
  DirectoryContactOut,
  FormFieldOut,
  FormSubmissionOut,
  MyAccountSubmissionOut,
  NoticeResponseOut,
  PollResultsOut,
  PublicDirectoryOut,
  StaffBoardMemberOut,
  StaffFormOut,
} from '../../core/apiTypes/index.js';

/** One question of a form or poll. */
export type FormField = FormFieldOut;

/** A form as GET /api/forms sends it to staff. */
export type CityForm = StaffFormOut;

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

export type FormSubmission = FormSubmissionOut;

/** A submission as its sender sees it in My Account. */
export type OwnSubmission = MyAccountSubmissionOut;

export type DirectoryContact = DirectoryContactOut;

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

export type BoardSeat = StaffBoardMemberOut;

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
export type PublicBoardSeat = PublicDirectoryOut['boards'][number];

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

/** The whole form of a post, with the file to upload. */
export type NoticeFormValues = NoticeDraft & { file: File | null };

/** A job application or a bidder's registration. */
export type NoticeResponse = NoticeResponseOut;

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

export type PollResults = PollResultsOut;

/** A form or poll as the public site reads it. */
export interface PublicForm extends Pick<CityForm, 'id' | 'slug' | 'title' | 'form_kind' | 'description' | 'allow_anonymous' | 'show_poll_results' | 'closes_at' | 'poll_results'> {
  fields: CustomQuestion[];
}
