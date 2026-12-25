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
  hourly_fee: string;
  deposit_amount: string;
  capacity: string;
  rules: string;
  is_active: boolean;
  sort_order: number;
}

/** A time a facility is taken. */
export interface BookedSlot {
  facility_id: number;
  facility_name?: string;
  event_date: string;
  rental_mode: string;
  start_time: string;
  end_time: string;
}

/** A meeting, event or reservation on the public calendar. */
export interface CalendarItem {
  uid: string;
  kind: string;
  title: string;
  event_date: string;
  start_time: string;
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
  created_at: string | null;
}

/** A facility reservation as staff see it. */
export interface Reservation {
  id: number;
  reservation_number: string;
  facility_id: number;
  facility_name: string;
  event_date: string;
  rental_mode: string;
  start_time: string;
  end_time: string;
  event_title: string;
  requester_name: string;
  requester_email: string;
  requester_phone: string;
  notes: string;
  fee_amount: string;
  payment_status: string;
  status: string;
  staff_notes: string;
  contact_verified?: boolean;
}

/** What looking a reservation up by its number answers. */
export interface ReservationLookup {
  id: number;
  reservation_number: string;
  facility_name: string;
  event_date: string;
  fee_amount: string;
  payment_status: string;
  status: string;
  /** The lookup does not send this today. */
  staff_notes?: string;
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
  fee_amount: string;
  is_public: boolean;
  status: string;
  enrolled_count: number;
  waitlist_count: number;
  spots_remaining: number | null;
  is_full: boolean;
  /** Not sent: a program's name is its title. */
  name?: string;
}

/** A registration as the public is told of it: just made, confirmed or looked up. */
export interface PublicRegistration {
  id: number;
  registration_number: string;
  program_id: number;
  status: string;
  program_title: string;
  hold_expires_at: string | null;
  participant_name?: string;
  fee_amount?: string;
  payment_status?: string;
  confirmation_emailed?: boolean;
}

/** A registration on a program's roster. */
export interface RosterRegistration {
  id: number;
  registration_number: string;
  participant_name: string;
  participant_age: string;
  guardian_name: string;
  contact_email: string;
  contact_phone: string;
  emergency_contact: string;
  notes: string;
  status: string;
  fee_amount: string;
  payment_status: string;
  hold_expires_at?: string | null;
}

export type ShowToast = (message: string, type?: string) => void;
