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

/** The accessibility check the server ran while it stored a PDF or an Office file. Other files have none. */
export interface UploadCheck {
  policy: string;
  reason: string;
  compliant: boolean;
  /** Only for a PDF. */
  score?: number;
}

/** A document attached to an agenda or backlog item. */
export interface AgendaDoc {
  id: number;
  position: number;
  title: string;
  filename: string;
  content_type: string;
  doc_type: 'PDF' | 'DOCX' | 'XLSX' | 'PPTX' | 'CSV' | 'PNG' | 'JPG' | 'TEXT';
  size_bytes: number;
  sha256: string;
  object_key: string;
  created_at: string;
  /** Sent with an agenda, not with the backlog. */
  alt_text?: string;
  /** Sent with an agenda for PDF attachments. */
  has_web_version?: boolean;
  needs_accessibility_fix?: boolean;
  /** Only on the file just uploaded to the backlog. An upload to an agenda answers it beside the agenda. */
  upload_check?: UploadCheck | null;
}

/** One member's vote, as the server stores it. The server does not check which keys a stored vote has. */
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
  revision_status: '' | 'revised' | 'addendum';
  video_timestamp: string;
  ordinance_number: string;
  minutes_action: string;
  minutes_motion_by: string;
  minutes_second_by: string;
  minutes_vote: string;
  minutes_notes: string;
  minutes_roll_call: RollCallVote[];
  /** It was added after the agenda was published. */
  added_late?: boolean;
  documents: AgendaDoc[];
}

export interface AgendaLogEntry {
  id: number;
  action: string;
  actor: string;
  note: string;
  created_at: string;
}

/** What the lists and the detail of an agenda both send. */
interface AgendaBase {
  id: number;
  title: string;
  body: string;
  /** The name of one of the city's categories. */
  status: string;
  meeting_date: string | null;
  meeting_time: string;
  finalized_at: string | null;
  amended_at: string | null;
  cancelled_at?: string | null;
  created_at: string;
  updated_at: string;
  media_url: string;
  media_type: '' | 'video' | 'audio';
  minutes_status: 'draft' | 'approved';
}

/** An agenda as `/api/agendas/:id` returns it, as do the requests that change one. */
export interface Agenda extends AgendaBase {
  /** The city's date of `finalized_at`, or ''. */
  finalized_date: string;
  activity_log: AgendaLogEntry[];
  has_transcript: boolean;
  has_captions: boolean;
  media_transcript: string;
  media_captions_name: string;
  media_captions_confirmed: boolean;
  has_uploaded_packet: boolean;
  uploaded_packet_key: string;
  uploaded_packet_name: string;
  has_uploaded_minutes: boolean;
  uploaded_minutes_key: string;
  uploaded_minutes_name: string;
  minutes_attendance: string;
  minutes_notes: string;
  live_item_id: number | null;
  live_board_active: boolean;
  /** When it is set to publish itself, or null. */
  scheduled_publish_at: string | null;
  items: AgendaItem[];
}

/** A row of `/api/agendas`, `/api/agendas/council` or `/api/agendas/public`. */
export interface AgendaSummary extends AgendaBase {
  /** When to post an agenda that is still to be published. Only `/api/agendas` sends it. */
  post_by?: string | null;
  item_count: number;
  doc_count: number;
  /** The council and public lists send these; `/api/agendas` does not. */
  has_transcript?: boolean;
  has_captions?: boolean;
  has_uploaded_packet?: boolean;
  /** Bytes of "summary", "packet" and "minutes", for those that are known. */
  pdf_sizes?: Record<string, number>;
  /** The public list says whether the meeting is today or later by the city's clock. */
  upcoming?: boolean;
}

export interface AgendaCategory {
  name: string;
  warn_on_leave: boolean;
  /** Not sent: the server answers a category with its name and `warn_on_leave` only. */
  is_final?: never;
}

/** `/api/agendas/preferences`. It also carries the site settings, which no agenda screen reads. */
export interface AgendaPreferences {
  include_item_cover_sheets: boolean;
  include_page_numbers: boolean;
  city_name: string;
  meeting_location: string;
  meeting_time: string;
  other_notes: string;
  footer_disclosures: string;
  bodies: string[];
  /** The ones among them that a council member can propose an item to. */
  proposal_bodies: string[];
  sections: string[];
  categories: AgendaCategory[];
  posting_notice_hours: number;
}

/** A todo that is on no agenda yet. */
export interface BacklogItem {
  id: number;
  position: number;
  title: string;
  description: string;
  section: string;
  presenter: string;
  recommended_motion: string;
  fiscal_impact: string;
  revision_status: '' | 'revised' | 'addendum';
  target_body: string;
  target_date: string | null;
  todo_status: '' | 'open' | 'in_progress' | 'done';
  assigned_to: string;
  recurrence: 'none' | 'every_agenda' | 'monthly' | 'quarterly' | 'yearly' | 'first_agenda_month';
  recurrence_month: number | null;
  source_agenda_id: number | null;
  source_agenda_title: string;
  source_item_id: number | null;
  completed_at: string | null;
  created_at: string;
  folder: string;
  documents: AgendaDoc[];
}

export interface SubmissionDoc {
  id: number;
  title: string;
  filename: string;
  size_bytes: number;
  approval_status: 'pending' | 'approved' | 'declined';
  review_note: string;
  uploaded_username: string;
  created_at: string;
}

/** A proposal from a council member or a member of staff, as the list of proposals sends it. */
export interface Submission {
  id: number;
  submitted_username: string;
  /** "" when the account has no name. */
  submitted_name: string;
  title: string;
  description: string;
  section: string;
  recommended_motion: string;
  fiscal_impact: string;
  target_date: string | null;
  target_note: string;
  status: 'pending' | 'accepted' | 'declined';
  item_removed: boolean;
  accepted_agenda_id: number | null;
  accepted_agenda_title: string | null;
  accepted_agenda_date: string | null;
  reviewed_username: string;
  review_note: string;
  created_at: string;
  reviewed_at: string | null;
  target_agenda_id: number | null;
  target_agenda_title: string | null;
  target_agenda_date: string | null;
  documents: SubmissionDoc[];
}

/** An open council agenda that a proposal can ask for. */
export interface TargetAgenda {
  id: number;
  title: string;
  body: string;
  meeting_date: string | null;
}

/** A person in the public comment queue, as the public sees one. */
export interface Speaker {
  /** Only in the answer to sending it in: no receipt was emailed. */
  receipt_held_back?: boolean;
  id: number;
  agenda_id: number;
  agenda_item_id: number | null;
  speaker_name: string;
  organization: string;
  stance: 'in_favor' | 'opposed' | 'neutral';
  queue_order: number;
  /** 1 for whoever speaks now or next; null once they no longer wait. */
  queue_place: number | null;
  status: 'waiting' | 'speaking' | 'completed' | 'skipped' | 'cancelled';
  speaking_seconds: number;
  created_at: string;
  item_title: string;
  item_position: number | null;
}

/** A speaker as `/api/agendas/:id/speakers` sends one to staff. */
export interface StaffSpeaker extends Speaker {
  topic_note: string;
  email: string;
  phone: string;
}

/** What every answer about an online public comment holds. */
export interface AgendaComment {
  id: number;
  agenda_item_id: number | null;
  item_title: string;
  author_name: string;
  body: string;
  created_at: string;
}

/** A comment as a published meeting lists it. */
export interface PublicComment extends AgendaComment {
  item_position: number | null;
}

/** The answer to sending a comment. */
export interface SubmittedComment extends AgendaComment {
  status: 'approved' | 'hidden';
}

/** A comment as staff see it. */
export interface StaffComment extends PublicComment {
  status: 'approved' | 'hidden';
  author_email: string;
  author_address: string;
  author_username: string;
}

/** A meeting as `/api/agendas/public/:id` returns it. */
export interface PublicAgenda {
  id: number;
  title: string;
  body: string;
  meeting_date: string | null;
  meeting_time: string;
  media_url: string;
  media_type: '' | 'video' | 'audio';
  media_transcript: string;
  has_transcript: boolean;
  has_captions: boolean;
  minutes_status: 'draft' | 'approved';
  items: Pick<AgendaItem, 'id' | 'title' | 'section' | 'description' | 'position' | 'presenter' | 'recommended_motion'
    | 'video_timestamp'>[];
  /** Comments submitted on this screen are added without their item's position. */
  public_comments: (PublicComment | SubmittedComment)[];
  comments_open?: boolean;
  speakers_open?: boolean;
  cancelled?: boolean;
  meeting_location?: string;
  live_board_open?: boolean;
}

export interface VoteTally {
  aye: number;
  nay: number;
  abstain: number;
}

/** `/api/agendas/public/:id/live-board`. */
export interface LiveBoard {
  agenda_id: number;
  agenda_title: string;
  /** '' when the meeting has no date. */
  meeting_date: string;
  meeting_time: string;
  live_board_active: boolean;
  live_item_id: number | null;
  active_item: (Pick<AgendaItem, 'id' | 'position' | 'title' | 'section' | 'recommended_motion' | 'minutes_action'
    | 'minutes_motion_by' | 'minutes_second_by' | 'minutes_vote' | 'minutes_roll_call'> & { tally: VoteTally }) | null;
  active_speaker: Speaker | null;
  waiting_speakers: Speaker[];
  items_summary: Pick<AgendaItem, 'id' | 'position' | 'title' | 'minutes_action' | 'minutes_vote'>[];
}

export interface MeetingTemplate {
  id: number;
  name: string;
  body: string;
  meeting_time: string;
  items: Pick<AgendaItem, 'title' | 'description' | 'section' | 'presenter' | 'recommended_motion' | 'fiscal_impact'>[];
  item_count: number;
  created_at: string;
  updated_at: string;
}

export interface DocumentTemplate {
  id: number;
  name: string;
  doc_kind: 'resolution' | 'ordinance' | 'proclamation' | 'memo';
  description: string;
  body_template: string;
  is_system: boolean;
  created_at: string;
  updated_at: string;
}

/** A row of `/api/agendas/ordinance-history`. */
export interface OrdinanceRecord {
  item_id: number;
  ordinance_number: string;
  title: string;
  body: string;
  /** '' when the meeting has no date. */
  meeting_date: string;
  agenda_id: number;
  agenda_title: string;
  minutes_action: string;
  minutes_motion_by: string;
  minutes_second_by: string;
  minutes_vote: string;
  minutes_roll_call: RollCallVote[];
}

/** A save or failure note under a form; `error` keeps the server's field details. */
export interface FormMessage {
  /** About the recording, which has its own place on the page. */
  recording?: boolean;
  text: string;
  isError: boolean;
  error?: unknown;
  /** Nobody pressed a button for it, so it leaves the focus alone. */
  byItself?: boolean;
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

/** What `/api/agendas/:id/readiness` answers. */
export interface Readiness {
  problems: { text: string; fix: 'date' | 'recording' | 'item'; item_id: number | null }[];
  notes: string[];
  post_by: string | null;
  late: boolean;
  notice_hours: number;
}

/** What `/api/agendas/next-meeting` suggests for a new agenda of a board. */
export interface NextMeeting {
  title: string;
  meeting_date: string;
  meeting_time: string;
  /** The meeting that `items` are from. */
  items_from: string;
  items: { id: number; title: string; section: string; standing: boolean }[];
  minutes: { id: number; title: string; meeting_date: string } | null;
}
