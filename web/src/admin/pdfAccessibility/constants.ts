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

import type { Checklist, Exemption, ExemptionType, PolicySettings } from './types.js';


export const WEB_ONLY_TYPES = ['record', 'notice'];

/** One name for each state, wherever staff see it. */
export const TRIAGE_LABELS: Record<string, string> = { active: 'Active', archive_candidate: 'Archive candidate', archived_exempt: 'Exempt' };
export const WEB_VERSION_LABELS: Record<string, string> = { draft: 'draft, not published', approved: 'published', stale: 'out of date' };
export const REQUEST_LABELS: Record<string, string> = { open: 'Open', in_progress: 'In progress', fulfilled: 'Fulfilled', declined: 'Declined' };

export const EXEMPTION_CONDITIONS: Record<ExemptionType, [string, string][]> = {
  archived_web: [
    ['kept_for_reference', 'It is kept only for reference, research or recordkeeping'],
    ['unchanged_since_archiving', 'It has not been changed since it was archived'],
  ],
  preexisting_document: [
    ['posted_before_compliance_date', 'It was posted on the site before the compliance date'],
    ['not_used_and_not_instructions', 'Nobody currently uses it to apply, gain access, pay, comment, follow a rule or take part, and it is not instructions or a guide for doing any of these.'],
  ],
};

export const EMPTY_EXEMPTION: Exemption = { exemption_type: 'archived_web', document_date: '', conditions: {} };

export const SETTINGS_TEXT_FIELDS: [keyof PolicySettings, string, string, string?][] = [
  ['contact_name', 'Accessibility contact name', 'text'],
  ['contact_title', 'Contact job title', 'text'],
  ['contact_phone', 'Contact phone', 'tel'],
  ['contact_email', 'Contact email', 'email', 'Also gets an email about each new request for an accessible version.'],
  ['remediation_target', 'When older documents will be fixed (shown to residents)', 'text'],
];

export const EMPTY_CHECKLIST: Checklist = {
  numbers_dates_checked: false,
  headings_tables_order_checked: false,
  alt_text_checked: false,
  visual_keyboard_checked: false,
  review_note: '',
};
