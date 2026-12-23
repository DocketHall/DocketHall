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

/**
 * A document attached to an agenda item.
 * @typedef {object} AgendaDoc
 * @property {number} id
 * @property {string} title
 * @property {string} [filename]
 * @property {string} [doc_type]
 * @property {number} [size_bytes]
 * @property {string} [alt_text]
 */

/**
 * An item on an agenda, with what the minutes record about it.
 * @typedef {object} AgendaItem
 * @property {number} id
 * @property {number} position
 * @property {string} title
 * @property {string} [section]
 * @property {string} [description]
 * @property {string} [presenter]
 * @property {string} [recommended_motion]
 * @property {string} [fiscal_impact]
 * @property {string} [revision_status]
 * @property {string} [video_timestamp]
 * @property {string} [ordinance_number]
 * @property {string} [minutes_action]
 * @property {string} [minutes_motion_by]
 * @property {string} [minutes_second_by]
 * @property {string} [minutes_vote]
 * @property {string} [minutes_notes]
 * @property {any[]} [minutes_roll_call] Each member's vote, as the server stores it.
 * @property {AgendaDoc[]} [documents]
 */

/**
 * An agenda as `/api/agendas/:id` returns it.
 * @typedef {object} Agenda
 * @property {number} id
 * @property {string} title
 * @property {string} [body]
 * @property {string} [status]
 * @property {string} [meeting_date]
 * @property {string} [meeting_time]
 * @property {string} [finalized_at]
 * @property {string} [amended_at]
 * @property {{ action: string, actor?: string, note?: string, created_at?: string }[]} [activity_log]
 * @property {string} [media_url]
 * @property {string} [media_type]
 * @property {string} [media_transcript]
 * @property {string} [media_captions_name]
 * @property {boolean} [media_captions_confirmed]
 * @property {boolean} [has_uploaded_packet]
 * @property {string} [uploaded_packet_name]
 * @property {boolean} [has_uploaded_minutes]
 * @property {string} [uploaded_minutes_name]
 * @property {string} [minutes_status]
 * @property {any} [minutes_attendance] Members present, as the server stores it.
 * @property {string} [minutes_notes]
 * @property {AgendaItem[]} [items]
 */

/**
 * A save or failure note under a form; `error` keeps the server's field details.
 * @typedef {{ text: string, isError: boolean, error?: any }} FormMessage
 */

export {};
