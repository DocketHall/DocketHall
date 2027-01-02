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
  PublicSpotBookingOut,
  PublicSpotMapOut,
  PublicSpotOrderOut,
  PublicSpotOut,
  SpotBookingOut,
  SpotFieldOut,
  SpotGroupOut,
  SpotMapOut,
  SpotOrderOut,
  SpotOut,
  SpotPeriodOnSaleOut,
  StaffSpotPeriodOut,
} from '../../core/apiTypes/index.js';

/** Shapes of the spot reservation data the API sends. See api/app/modules/spots/. */

export type SpotField = SpotFieldOut;

/** A period as the public list sends it. */
export type PublicSpotPeriod = SpotPeriodOnSaleOut;

/** A period as staff see it. */
export type StaffSpotPeriod = StaffSpotPeriodOut;

/** What every diagram needs of a spot and of a group, whoever is looking. */
export interface DiagramSpot {
  id: number;
  label: string;
  row: number;
  col: number;
}

export interface DiagramGroup<S extends DiagramSpot = DiagramSpot> {
  id: number;
  label: string;
  pos_row: number;
  pos_col: number;
  spots: S[];
}

export interface MapLook {
  scene_above?: '' | 'lake' | 'road';
  scene_below?: '' | 'lake' | 'road';
  group_style?: '' | 'rack';
}

export type PublicSpot = PublicSpotOut;

export type PublicSpotMap = PublicSpotMapOut;

export type StaffSpot = SpotOut;

export type StaffSpotGroup = SpotGroupOut;

export type StaffSpotMap = SpotMapOut;

export type PublicSpotBooking = PublicSpotBookingOut;

/** A buyer's own order. */
export type PublicSpotOrder = PublicSpotOrderOut;

/** An order on screen: `endsAt` is when the hold ends by this device's clock. */
export type ShownSpotOrder = PublicSpotOrder & { endsAt: number };

export type StaffSpotBooking = SpotBookingOut;

export type StaffSpotOrder = SpotOrderOut;

/** The answers about one spot, by question key. */
export type SpotAnswers = Record<string, string>;

/** What the buyer has typed for the application. Answers are by spot id. */
export interface SpotDraft {
  answers: Record<string, SpotAnswers>;
  address: string;
  waiver_accepted: boolean;
  file: File | null;
}

export interface SpotBuyer {
  name: string;
  email: string;
  phone: string;
}

/** A spot chosen on the public diagram. */
export interface PickedSpot {
  id: number;
  label: string;
  price_cents: number;
  mapName: string;
}

export interface PaperSale {
  name: string;
  email: string;
  phone: string;
  address: string;
  payment_method: string;
  payment_ref: string;
  /** What each spot costs instead of the price of the season, as typed. Blank is the usual price. */
  reduced_price: string;
  price_reason: string;
  application_received: boolean;
  /** By spot id. */
  answers: Record<number, SpotAnswers>;
}

export interface ReceivedPayment {
  payment_method: string;
  payment_ref: string;
}

/** Runs one request. A refusal is a toast. Resolves to whether it worked. */
export type RunAction = (action: () => Promise<unknown>, done: string) => Promise<boolean>;
