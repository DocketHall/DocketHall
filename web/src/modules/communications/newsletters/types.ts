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

export interface AudienceOption {
  id: string;
  label: string;
  kind: 'list' | 'group';
  count: number;
}

export interface AudienceData {
  lists: AudienceOption[];
  groups: AudienceOption[];
}

export interface DigestItem {
  title?: string;
  when?: string;
  location?: string;
  status?: string;
  body?: string;
  url?: string;
}

export interface DigestSection {
  kind: 'announcements' | 'events' | 'meetings' | 'note';
  heading: string;
  items: DigestItem[];
}

export interface DigestIssue {
  id: number;
  slug: string;
  topic: string;
  subject: string;
  subtitle: string;
  window_start: string;
  window_end: string;
  sections: DigestSection[];
  status: 'draft' | 'scheduled' | 'sent';
  /** False when the digest goes only to DocketHall groups, so it has no public archive page. */
  archive_public: boolean;
  sent_at: string | null;
  recipient_count: number;
  created_by: string;
  sent_by: string;
  created_at: string;
}

export interface MailchimpImportResult {
  dry_run: boolean;
  topic: string;
  valid: number;
  new: number;
  already_subscribed: number;
  skipped_status: number;
  invalid: number;
}

export const SECTION_KIND_LABELS: Record<DigestSection['kind'], string> = {
  announcements: 'Announcements',
  events: 'Events',
  meetings: 'Meetings',
  note: 'Did You Know?',
};

export function toggleIn(list: string[], id: string): string[] {
  return list.includes(id) ? list.filter((x) => x !== id) : [...list, id];
}
