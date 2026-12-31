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

/** Shapes of the calendar, reservation and program data the API sends. See api/app/modules/calendar/ and reservations/. */

export interface Facility {
  id: number;
  name: string;
  description: string;
  daily_fee: string;
  /** Like the daily fee it may be a formula, such as "$150.00 + $100.00 per hour". "" when rented by the day only. */
  hourly_fee: string;
  hour_rounding: 'exact' | 'up';
  /** What some lengths of time cost. In the staff list only. */
  hourly_examples?: string;
  deposit_amount: string;
  capacity: string;
  rules: string;
  is_active: boolean;
  sort_order: number;
  /** These two are in the staff list only. Deleting the facility deletes its reservations. */
}

/** A time a facility is taken. */
export interface BookedSlot {
  facility_id: number;
  /** Only in the public calendar, not with the list of facilities. */
  facility_name?: string;
  event_date: string;
  rental_mode: 'full_day' | 'hourly';
  start_time: string;
  end_time: string;
  /** Held by a request that staff have not answered yet. */
  pending?: boolean;
}

/** A meeting, event or reservation on the public calendar. */
export interface CalendarItem {
  uid: string;
  kind: 'meeting' | 'event' | 'reservation';
  title: string;
  event_date: string;
  /** A reservation sends "All Day", or its hours as "start-end". */
  start_time: string;
  /** Only an event has one. */
  end_time?: string;
  location: string;
  category: string;
  description: string;
}

/** A month of the public calendar. A facility's own page has no items. */
export interface PublicCalendar {
  month?: string;
  facilities: Facility[];
  items: CalendarItem[];
  booked_slots: BookedSlot[];
}

/** A city event as staff see it. */
export interface CalendarEvent {
  id: number;
  title: string;
  event_date: string;
  start_time: string;
  end_time: string;
  location: string;
  category: string;
  description: string;
  is_public: boolean;
  created_by: string;
  created_at: string;
}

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
  /** The staff list names the meeting or event that this request or booking collides with. */
  city_conflict?: string;
  holiday_note?: string;
  /** The staff list names the other requests that wait for the same time. */
  other_requests?: string;
}

/** The body of a change to a reservation. The server takes only the values that `Reservation` lists. */
export interface SavedReservation extends Reservation {
  /** Whether the renter was emailed. Only with a new status. */
  told?: string;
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
export interface ReservationLookup {
  id: number;
  reservation_number: string;
  facility_name: string;
  event_date: string;
  rental_mode: 'full_day' | 'hourly';
  start_time: string;
  end_time: string;
  event_title: string;
  fee_text: string;
  total_cents: number;
  payment_status: 'unpaid' | 'paid' | 'waived';
  status: 'unconfirmed' | 'pending' | 'approved' | 'declined' | 'cancelled';
}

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

type RegistrationStatus = 'confirmed' | 'waitlisted' | 'cancelled' | 'declined';
type PaymentStatus = 'unpaid' | 'paid' | 'waived';

/** A registration as the public is told of it: just made, confirmed or looked up. */
export interface PublicRegistration {
  /** Only in the answer to sending it in: no receipt was emailed. */
  receipt_held_back?: boolean;
  program_cancelled?: boolean;
  id: number;
  registration_number: string;
  program_id: number;
  status: RegistrationStatus;
  program_title: string;
  hold_expires_at: string | null;
  /** Only when just made, as are the other details of the participant. */
  participant_name?: string;
  participant_age?: string;
  guardian_name?: string;
  notes?: string;
  confirmation_emailed?: boolean;
  /** When just made or looked up, not in the answer to an emailed link. So are the five after it. */
  fee_text?: string;
  total_cents?: number;
  payment_status?: PaymentStatus;
  schedule_summary?: string;
  start_date?: string;
  created_at?: string;
  updated_at?: string;
}

/** A registration on a program's roster, or as staff just changed it. */
export interface RosterRegistration {
  id: number;
  registration_number: string;
  program_id: number;
  participant_name: string;
  participant_age: string;
  guardian_name: string;
  contact_email: string;
  contact_phone: string;
  emergency_contact: string;
  notes: string;
  status: RegistrationStatus;
  fee_text: string;
  total_cents: number;
  payment_status: PaymentStatus;
  staff_notes: string;
  created_at: string;
  updated_at: string;
  /** These three are '' in the answer to a change. */
  program_title: string;
  schedule_summary: string;
  start_date: string;
  hold_expires_at: string | null;
}

/** The body of a change to a registration. The server takes only the values that `RosterRegistration` lists. */
export interface RegistrationChange {
  status?: string;
  payment_status?: string;
  staff_notes?: string;
}

