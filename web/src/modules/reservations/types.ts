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

/** What the public reservation pages read of the data the API sends. See api/app/modules/reservations/. */
import type { ComponentProps, ComponentType } from 'react';
import type CalendarPublicTab from '../calendar/CalendarPublicTab.jsx';

export interface RentedFacility {
  id: number;
  name: string;
  description: string;
  daily_fee: string;
  hourly_fee: string;
  deposit_amount: string;
}

export interface RentedProgram {
  id: number;
  title: string;
  description: string;
  fee_text: string;
  start_date: string;
}

/** A reservation as My Account lists it. */
export interface AccountReservation {
  id: number;
  reservation_number: string;
  facility_name: string;
  event_title: string;
  event_date: string;
  rental_mode: 'full_day' | 'hourly';
  start_time: string;
  end_time: string;
  status: 'unconfirmed' | 'pending' | 'approved' | 'declined' | 'cancelled';
  fee_text: string;
  total_cents: number;
  payment_status: 'unpaid' | 'paid' | 'waived';
  created_at: string;
}

export type Visitor = ComponentProps<typeof CalendarPublicTab>['me'];

/** One thing another module rents, as the index page lists it. */
export interface RentalCard {
  slug: string;
  name: string;
  description?: string;
  price?: string;
}

export type RentalPage = ComponentType<{ me?: Visitor; slug: string; stripeEnabled: boolean; paymentChecks: number }>;

/** What a module adds to the Reservations & Rentals page, the default export of src/modules/<module id>/reserve.tsx. */
export interface ModuleRental {
  heading: string;
  url: string;
  items: (answer: unknown) => RentalCard[];
  Page: RentalPage;
}

/** Something offered for rent, as it is being read. */
export interface Source<T> {
  list: T[] | null;
  error: string;
  loading: boolean;
  load: () => void;
}

/** A source that the city can switch off. */
export interface Offered<T> extends Source<T> {
  on: boolean;
}

/** The rentals one module adds. */
export interface ModuleRentalSource extends Source<RentalCard> {
  id: string;
  heading: string;
  Page?: RentalPage;
}

/** Rentals that have been read, and so have their page. */
export type LoadedRentalSource = ModuleRentalSource & { Page: RentalPage };
