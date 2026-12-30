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

import { formatDateOnly } from '../../../core/api.js';

/** The public PDFs of a meeting, for a request that says which one is meant. */
export function meetingDocuments(agenda: {
  id: number;
  title: string;
  meeting_date: string | null;
  minutes_status: string;
  has_uploaded_packet?: boolean;
}) {
  const meeting = `${agenda.title}${agenda.meeting_date ? ` (${formatDateOnly(agenda.meeting_date)})` : ''}`;
  const packet = `/api/agendas/public/${agenda.id}/packet.pdf`;
  const documents = [
    { label: 'Full packet', url: packet, sourceType: 'agenda_packet' },
  ];
  // A packet made elsewhere has no summary: its address gives the whole file again.
  if (!agenda.has_uploaded_packet) {
    documents.push({ label: 'Summary (agenda only)', url: `${packet}?summary=1`, sourceType: 'agenda_packet' });
  }
  if (agenda.minutes_status === 'approved') {
    documents.push({ label: 'Minutes', url: `/api/agendas/public/${agenda.id}/minutes.pdf`, sourceType: 'agenda_minutes' });
  }
  return documents.map((d) => ({ ...d, title: `${meeting}: ${d.label}`, sourceId: agenda.id }));
}
