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

/** Shapes of the spot reservation data the API sends. See api/app/modules/spots/. */

export interface SpotField {
  key: string;
  label: string;
  type: 'text' | 'select';
  options: string[];
  required: boolean;
}

export interface SpotPeriod {
  id: number;
  name: string;
  sales_open_at: string;
  sales_close_at: string;
  starts_at: string;
  ends_at: string;
  price_cents: number;
  hold_minutes: number;
  fields: SpotField[];
  waiver_text: string;
  address_required: boolean;
  attachment_required: boolean;
  attachment_label: string;
  is_active: boolean;
  pay_later_days: number;
  pay_later_instructions: string;
  link_name: string;
  on_sale: boolean;
  sales_closed: boolean;
  residents_only: boolean;
  household_limit: number;
}

/** A period as the public list sends it. */
export interface PublicSpotPeriod extends SpotPeriod {
  maps: { id: number; name: string; description: string }[];
  email_required: boolean;
}

/** A period as staff see it. */
export interface StaffSpotPeriod extends SpotPeriod {
  map_ids: number[];
  /** Whether residents see any of its maps. */
  has_shown_map: boolean;
}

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

export interface PublicSpot extends DiagramSpot {
  price_cents: number;
  state: 'open' | 'taken' | 'unavailable';
}

export interface PublicSpotMap extends Required<MapLook> {
  id: number;
  name: string;
  description: string;
  groups: DiagramGroup<PublicSpot>[];
}

export interface StaffSpot extends DiagramSpot {
  is_blocked: boolean;
}

export interface StaffSpotGroup extends DiagramGroup<StaffSpot> {
  price_cents: number | null;
}

export interface StaffSpotMap extends Required<MapLook> {
  id: number;
  name: string;
  description: string;
  permit_type_id: number | null;
  is_active: boolean;
  sort_order: number;
  groups: StaffSpotGroup[];
}

export interface PublicSpotBooking {
  id: number;
  spot_id: number;
  spot_label: string;
  map_name: string;
  price_cents: number;
  status: 'held' | 'confirmed' | 'expired' | 'cancelled';
  tag_number: string;
}

type OrderStatus = 'held' | 'confirmed' | 'expired' | 'cancelled' | 'awaiting_payment';
type OrderPaymentStatus = 'unpaid' | 'paid' | 'partial_refund' | 'refunded';

/** A buyer's own order. */
export interface PublicSpotOrder {
  id: number;
  order_number: string;
  status: OrderStatus;
  payment_status: OrderPaymentStatus;
  total_cents: number;
  hold_expires_at: string;
  hold_seconds_left: number;
  can_extend_hold: boolean;
  details_complete: boolean;
  buyer_name: string;
  pay_by: string;
  payment_url: string;
  other_ways_to_pay: string;
  online_payment: boolean;
  emails_payment_link: boolean;
  needs_email_confirmation: boolean;
  period: SpotPeriod;
  bookings: PublicSpotBooking[];
}

/** An order on screen: `endsAt` is when the hold ends by this device's clock. */
export type ShownSpotOrder = PublicSpotOrder & { endsAt: number };

export interface StaffSpotBooking extends PublicSpotBooking {
  map_id: number;
  answers: SpotAnswers;
  permit_id: number | null;
  refunded_cents: number;
}

export interface StaffSpotOrder {
  id: number;
  order_number: string;
  period_id: number;
  buyer_name: string;
  buyer_email: string;
  buyer_phone: string;
  buyer_address: string;
  total_cents: number;
  status: OrderStatus;
  payment_status: OrderPaymentStatus;
  payment_method: string;
  payment_ref: string;
  has_attachment: boolean;
  attachment_name: string;
  created_at: string;
  pay_by: string;
  bookings: StaffSpotBooking[];
}

/** The answers about one spot, by question key. */
export type SpotAnswers = Record<string, string>;

/** What the buyer has typed for the application. Answers are by spot id. */
export interface SpotDraft {
  answers: Record<string, SpotAnswers>;
  address: string;
  accepted: boolean;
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
  application_received: boolean;
}

export interface ReceivedPayment {
  payment_method: string;
  payment_ref: string;
}

/** Runs one request. A refusal is a toast, unless `onError` shows it in a form. Resolves to whether it worked. */
export type RunAction = (action: () => Promise<unknown>, done: string, onError?: (err: unknown) => void) => Promise<boolean>;
