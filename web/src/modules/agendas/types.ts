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
  AgendaActivityLogOut,
  AgendaCategoryOut,
  AgendaDetailOut,
  AgendaDocumentOut,
  AgendaItemOut,
  AgendaOut,
  AgendaPreferencesOut,
  AgendaReadinessOut,
  AgendaSpeakerOut,
  AgendaTemplateOut,
  BacklogItemOut,
  CouncilSubmissionDetailOut,
  CouncilSubmissionOut,
  CouncilTargetAgendaOut,
  DocTemplateOut,
  LiveBoardOut,
  NextMeetingOut,
  OrdinancePassageOut,
  PublicAgendaCommentOut,
  PublicAgendaOut,
  PublicSpeakerOut,
  RollCallVoteOut,
  StaffAgendaCommentOut,
  SubmittedDocumentOut,
  UploadCheckOut,
  VoteTallyOut,
} from '../../core/apiTypes/index.js';

/** The accessibility check the server ran while it stored a PDF or an Office file. Other files have none. */
export type UploadCheck = UploadCheckOut;

/** A document attached to an agenda or backlog item. */
export type AgendaDoc = AgendaDocumentOut;

/** One member's vote, as the server stores it. The server does not check which keys a stored vote has. */
export type RollCallVote = RollCallVoteOut;

/** An item on an agenda, with what the minutes record about it. */
export type AgendaItem = AgendaItemOut;

export type AgendaLogEntry = AgendaActivityLogOut;

/** An agenda as `/api/agendas/:id` returns it, as do the requests that change one. */
export type Agenda = AgendaDetailOut;

/** A row of `/api/agendas`, `/api/agendas/council` or `/api/agendas/public`. */
export type AgendaSummary = AgendaOut;

export type AgendaCategory = AgendaCategoryOut;

/** `/api/agendas/preferences`. It also carries the site settings, which no agenda screen reads. */
export type AgendaPreferences = AgendaPreferencesOut;

/** A todo that is on no agenda yet. */
export type BacklogItem = BacklogItemOut;

export type SubmissionDoc = SubmittedDocumentOut;

/** A proposal from a council member or a member of staff, as the list of proposals sends it. */
export type Submission = CouncilSubmissionDetailOut;

/** The proposal in the form. One just sent in has no files or decision yet. */
export type EditedSubmission = CouncilSubmissionOut & Partial<Pick<Submission, 'documents' | 'target_agenda_title' | 'target_agenda_date'>>;

/** An open council agenda that a proposal can ask for. */
export type TargetAgenda = CouncilTargetAgendaOut;

/** A person in the public comment queue, as the public sees one. */
export type Speaker = PublicSpeakerOut;

/** A speaker as `/api/agendas/:id/speakers` sends one to staff. */
export type StaffSpeaker = AgendaSpeakerOut;

/** What every answer about an online public comment holds. */
export type AgendaComment = PublicAgendaCommentOut;

/** A comment as a published meeting lists it. */
export type PublicComment = PublicAgendaCommentOut;

/** A comment as staff see it. */
export type StaffComment = StaffAgendaCommentOut;

/** A meeting as `/api/agendas/public/:id` returns it. */
export type PublicAgenda = PublicAgendaOut;

export type VoteTally = VoteTallyOut;

/** `/api/agendas/public/:id/live-board`. */
export type LiveBoard = LiveBoardOut;

export type MeetingTemplate = AgendaTemplateOut;

export type DocumentTemplate = DocTemplateOut;

/** A row of `/api/agendas/ordinance-history`. */
export type OrdinanceRecord = OrdinancePassageOut;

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
export type Readiness = AgendaReadinessOut;

/** What `/api/agendas/next-meeting` suggests for a new agenda of a board. */
export type NextMeeting = NextMeetingOut;
