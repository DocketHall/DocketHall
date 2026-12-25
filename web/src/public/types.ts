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

/** Data and shapes that the public pages share. */

import type { BrandingPayload, UserPayload } from '../core/types.js';

/** `/api/branding`, as the public pages read it. */
export interface PublicBranding extends BrandingPayload {
  has_city_logo?: boolean;
  has_hero_image?: boolean;
  home_heading?: string;
  home_intro_body?: string;
  home_blog_enabled?: boolean;
  home_blog_count?: number;
  home_blog_style?: string;
  home_blog_position?: string;
  home_blog_heading?: string;
  home_hidden_cards?: string[];
  demo_mode?: boolean;
}

/** `/api/me`, with what only the public pages read. */
export interface PublicUser extends UserPayload {
  is_default_password?: boolean;
}

/** The switches of each module, by module id. */
export type PublicFeatures = NonNullable<BrandingPayload['public_features']>;

/** A page that a module supplies, from `/api/modules/public`. */
export interface ModulePageInfo {
  id: string;
  label: string;
  description: string;
  action_label: string;
  category: string;
}

/** A card on the home page. */
export interface ServiceCard {
  id: string;
  label: string;
  description: string;
  category: string;
  actionLabel: string;
  order: number;
  icon?: string;
  paysBills?: boolean;
}

export type CatalogState = 'loading' | 'ready' | 'error';

/** Shows a public page, or one thing on it. */
export type SelectTab = (tabId: string, slug?: string) => void;

/** Opens the sign-in dialog. */
export type OpenAuth = (nextUrl?: string, register?: boolean, reason?: string) => void;

export type AuthMode = 'login' | 'register' | 'forgot' | 'reset';

/** What the sign-in dialog opens with. */
export interface AuthModalState {
  open: boolean;
  register: boolean;
  nextUrl: string;
  reason: string;
  resetToken?: string;
}
