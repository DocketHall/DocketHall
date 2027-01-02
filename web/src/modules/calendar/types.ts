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
  BookedSlotOut,
  CalendarEventOut,
  CalendarItemOut,
  FacilityOut,
  ProgramRegistrationOut,
  PublicCalendarOut,
  RegistrationLookupOut,
  ReservationFacilityOut,
  ReservationLookupOut,
  StaffProgramRegistrationOut,
} from '../../core/apiTypes/index.js';

/** Shapes of the calendar, reservation and program data the API sends. See api/app/modules/calendar/ and reservations/. */

export type Facility = FacilityOut;

/** A facility as staff see it, with what some lengths of time cost. */
export type StaffFacility = ReservationFacilityOut;

/** A time a facility is taken. */
export type BookedSlot = BookedSlotOut;

/** A meeting, event or reservation on the public calendar. */
export type CalendarItem = CalendarItemOut;

/** A month of the public calendar. A facility's own page has no items. */
export type PublicCalendar = PublicCalendarOut;

/** A city event as staff see it. */
export type CalendarEvent = CalendarEventOut;

/** A facility reservation as staff see it. */
export interface Reservation {
  /** Only in the answer to sending it in: no receipt was emailed. */
  receipt_held_back?: boolean;
  id: number;
  reservation_number: string;
  facility_id: number;
  facility_name: string;
  event_date: string;
  rental_mode: 'full_day' | 'hourly';
  start_time: string;
  end_time: string;
  event_title: string;
  requester_name: string;
  requester_email: string;
  requester_phone: string;
  notes: string;
  /** The fee and deposit as people read them, and what is paid in all. */
  fee_text: string;
  total_cents: number;
  fee_cents: number;
  deposit_cents: number;
  /** How the fee was worked out. */
  fee_note: string;
  payment_status: 'unpaid' | 'paid' | 'waived';
  status: 'unconfirmed' | 'pending' | 'approved' | 'declined' | 'cancelled';
  staff_notes: string;
  reviewed_by: string;
  created_at: string;
  updated_at: string;
  contact_verified: boolean;
  approved_before_end?: boolean;
  /** What became of a deposit that was paid. Null until staff say so. */
  deposit_returned_cents?: number | null;
  deposit_settled_on?: string;
  deposit_reference?: string;
  deposit_kept_reason?: string;
  /** When the renter accepted the rental agreement, or null. */
  agreed_at?: string | null;
  /** The staff list names the meeting or event that this request or booking collides with. */
  city_conflict?: string;
  holiday_note?: string;
  /** The staff list names the other requests that wait for the same time. */
  other_requests?: string;
}

export interface ReservationChange {
  status?: string;
  payment_status?: string;
  fee_cents?: string;
  deposit_cents?: string;
  staff_notes?: string;
  /** Sent in the email about the new status, so only with one. */
  message_to_renter?: string;
}

/** What looking a reservation up by its number answers. */
export type ReservationLookup = ReservationLookupOut;

export interface Program {
  id: number;
  title: string;
  category: string;
  description: string;
  instructor: string;
  location: string;
  age_group: string;
  schedule_summary: string;
  start_date: string;
  end_date: string;
  registration_deadline: string;
  capacity: number;
  /** As staff wrote it, which may be a formula. In the staff list only. */
  fee_amount?: string;
  /** What a place costs, how that was worked out, and what the city says about it. */
  fee_text: string;
  fee_how: string;
  fee_note: string;
  is_public: boolean;
  status: 'open' | 'closed' | 'cancelled';
  created_at: string;
  updated_at: string;
  enrolled_count: number;
  waitlist_count: number;
  spots_remaining: number | null;
  is_full: boolean;
  /** Not sent: a program's name is its title. */
  name?: never;
}

/** A registration as the public is told of it: just made, confirmed or looked up. */
export type PublicRegistration = ProgramRegistrationOut & Partial<Pick<RegistrationLookupOut, 'program_cancelled'>>;

/** A registration on a program's roster, or as staff just changed it. */
export type RosterRegistration = StaffProgramRegistrationOut;

/** The body of a change to a registration. The server takes only the values that `RosterRegistration` lists. */
export interface RegistrationChange {
  status?: string;
  payment_status?: string;
  staff_notes?: string;
}

