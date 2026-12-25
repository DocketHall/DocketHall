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

/** The accessibility check the server ran while it stored a file. */
export interface UploadCheck {
  compliant?: boolean;
  reason?: string;
}

/** A document attached to an agenda or backlog item. */
export interface AgendaDoc {
  id: number;
  position: number;
  title: string;
  filename: string;
  doc_type: string;
  size_bytes: number;
  alt_text?: string;
  /** Only in the answer to an upload. */
  upload_check?: UploadCheck | null;
}

/** One member's vote, as the server stores it. */
export interface RollCallVote {
  member: string;
  vote: string;
}

/** An item on an agenda, with what the minutes record about it. */
export interface AgendaItem {
  id: number;
  position: number;
  title: string;
  section: string;
  description: string;
  presenter: string;
  recommended_motion: string;
  fiscal_impact: string;
  revision_status: string;
  video_timestamp: string;
  ordinance_number: string;
  minutes_action: string;
  minutes_motion_by: string;
  minutes_second_by: string;
  minutes_vote: string;
  minutes_notes: string;
  minutes_roll_call: RollCallVote[];
  documents: AgendaDoc[];
}

export interface AgendaLogEntry {
  action: string;
  actor?: string;
  note?: string;
  created_at?: string | null;
}

/** What the lists and the detail of an agenda both send. */
interface AgendaBase {
  id: number;
  title: string;
  body: string;
  status: string;
  meeting_date: string | null;
  meeting_time: string;
  finalized_at: string | null;
  amended_at: string | null;
  updated_at: string | null;
  media_url: string;
  media_type: string;
  minutes_status: string;
  has_transcript?: boolean;
  has_captions?: boolean;
  media_transcript?: string;
}

/** An agenda as `/api/agendas/:id` returns it. */
export interface Agenda extends AgendaBase {
  activity_log: AgendaLogEntry[];
  media_transcript: string;
  media_captions_name: string;
  media_captions_confirmed: boolean;
  has_uploaded_packet: boolean;
  uploaded_packet_name: string;
  has_uploaded_minutes: boolean;
  uploaded_minutes_name: string;
  minutes_attendance: string;
  minutes_notes: string;
  live_item_id: number | null;
  live_board_active: boolean;
  items: AgendaItem[];
}

/** A row of `/api/agendas`, `/api/agendas/council` or `/api/agendas/public`. */
export interface AgendaSummary extends AgendaBase {
  item_count: number;
  /** Bytes of "summary", "packet" and "minutes", for those that are known. */
  pdf_sizes?: Record<string, number>;
}

export interface AgendaCategory {
  name: string;
  warn_on_leave: boolean;
  is_final?: boolean;
}

/** `/api/agendas/preferences`. */
export interface AgendaPreferences {
  include_item_cover_sheets: boolean;
  include_page_numbers: boolean;
  city_name: string;
  meeting_location: string;
  meeting_time: string;
  other_notes: string;
  footer_disclosures: string;
  bodies: string[];
  sections: string[];
  categories: AgendaCategory[];
  posting_notice_hours: number;
}

/** A todo that is on no agenda yet. */
export interface BacklogItem {
  id: number;
  title: string;
  description: string;
  section: string;
  target_body: string;
  target_date: string | null;
  todo_status: string;
  assigned_to: string;
  recurrence: string;
  recurrence_month: number | null;
  folder: string;
  documents: AgendaDoc[];
}

export interface SubmissionDoc {
  id: number;
  filename: string;
  approval_status: string;
  review_note: string;
}

/** A proposal from a council member or a member of staff. */
export interface Submission {
  id: number;
  submitted_username: string;
  title: string;
  description: string;
  section: string;
  recommended_motion: string;
  fiscal_impact: string;
  target_date: string | null;
  target_note: string;
  status: string;
  item_removed: boolean;
  accepted_agenda_title: string | null;
  accepted_agenda_date: string | null;
  review_note: string;
  target_agenda_id: number | null;
  target_agenda_title: string | null;
  target_agenda_date: string | null;
  documents: SubmissionDoc[];
}

/** An open council agenda that a proposal can ask for. */
export interface TargetAgenda {
  id: number;
  title: string;
  meeting_date: string | null;
}

/** A person in the public comment queue. */
export interface Speaker {
  id: number;
  speaker_name: string;
  organization: string;
  stance: string;
  queue_order: number;
  status: string;
  speaking_seconds: number;
  item_title: string;
  /** Sent to staff only. */
  topic_note?: string;
}

/** An online public comment. The account and address fields are sent to staff only. */
export interface AgendaComment {
  id: number;
  item_title: string;
  author_name: string;
  body: string;
  status: string;
  created_at: string | null;
  author_email?: string;
  author_username?: string;
}

/** A meeting as `/api/agendas/public/:id` returns it. */
export interface PublicAgenda {
  id: number;
  title: string;
  body: string;
  meeting_date: string | null;
  media_url: string;
  media_type: string;
  media_transcript: string;
  has_transcript: boolean;
  has_captions: boolean;
  minutes_status: string;
  items: Pick<AgendaItem, 'id' | 'title' | 'section' | 'description' | 'position' | 'video_timestamp'>[];
  public_comments: AgendaComment[];
}

export interface VoteTally {
  aye: number;
  nay: number;
  abstain: number;
}

/** `/api/agendas/public/:id/live-board`. */
export interface LiveBoard {
  agenda_title: string;
  meeting_date: string;
  meeting_time: string;
  live_board_active: boolean;
  active_item: (Pick<AgendaItem, 'position' | 'title' | 'section' | 'recommended_motion' | 'minutes_action'
    | 'minutes_motion_by' | 'minutes_second_by' | 'minutes_vote' | 'minutes_roll_call'> & { tally: VoteTally }) | null;
  active_speaker: (Speaker & { item_title: string }) | null;
  waiting_speakers: Speaker[];
}

export interface MeetingTemplate {
  id: number;
  name: string;
  body: string;
  meeting_time: string;
  item_count: number;
}

export interface DocumentTemplate {
  id: number;
  name: string;
  doc_kind: string;
  description: string;
  body_template: string;
  is_system: boolean;
}

/** A row of `/api/agendas/ordinance-history`. */
export interface OrdinanceRecord {
  item_id: number;
  ordinance_number: string;
  title: string;
  body: string;
  meeting_date: string;
  minutes_action: string;
  minutes_motion_by: string;
  minutes_second_by: string;
  minutes_vote: string;
}

/** A save or failure note under a form; `error` keeps the server's field details. */
export interface FormMessage {
  text: string;
  isError: boolean;
  error?: unknown;
}

/** Takes a changed agenda, or works one out from the agenda on screen. */
export type UpdateAgenda = (update: Agenda | ((current: Agenda | null) => Agenda)) => void;

/** The agenda item a todo is being made from. */
export interface TodoContext {
  agendaId: number;
  itemId: number;
  title: string;
  body: string;
}
