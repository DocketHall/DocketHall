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

import type {
  DigestIssueOut,
  MailchimpImportResultOut,
  NewsletterAudiencesOut,
  NewsletterListOut,
  NewsletterStoriesOut,
  NewsletterStoryItemOut,
} from '../../../core/apiTypes/index.js';

export type AudienceOption = NewsletterListOut;

export type AudienceData = NewsletterAudiencesOut;

export type DigestItem = Partial<NewsletterStoryItemOut>;

export type DigestSection = Omit<NewsletterStoriesOut, 'items'> & { items: DigestItem[] };

export type DigestIssue = Omit<DigestIssueOut, 'sections'> & { sections: DigestSection[] };

export type MailchimpImportResult = MailchimpImportResultOut;

export const SECTION_KIND_LABELS: Record<DigestSection['kind'], string> = {
  announcements: 'Announcements',
  events: 'Events',
  meetings: 'Meetings',
  note: 'Did You Know?',
};

/** Nobody is never sent as a choice: the server takes an empty list to mean every subscriber. */
export function someoneIn(audiences: string[]) {
  if (!audiences.length) throw new Error('Select at least one mailing list or DocketHall group.');
  return audiences;
}

export function toggleIn(list: string[], id: string): string[] {
  return list.includes(id) ? list.filter((x) => x !== id) : [...list, id];
}
