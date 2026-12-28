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

import type { ElementType } from 'react';
import type { Features } from './features.js';
import type { JsonAnswer } from './types.js';
import { hasPermission, type Holder } from './roles.js';

/**
 * What each module shows on the pages every city shares, from src/modules/<module id>/site.jsx. These files load
 * with every page, so they hold only text, icons and lazy imports. Each may export:
 *   - icons: { [id]: { color, bg, border, glyph } }, and sectionIcons: { [staff page]: icon id }
 *   - actionLabels: { [category]: label } for Action Items
 *   - accountLinks: links to a person's own things, in the account menu, each with the `permission` it needs
 *   - switchesWhenOff: the switches to assume while the module is off, for pages it shares with another module
 *   - tabs: its pages on the public site. See PublicTab.
 *   - footer: links in the footer, under one of its headings
 *   - floating: { order, tab, Tool }, a button over every public page but its own, while the page `tab` is on
 */
export interface PublicTab {
  /** Its address. */
  id: string;
  order: number;
  label: string;
  description: string;
  actionLabel: string;
  /** The filter that shows its card. */
  category: string;
  Page: ElementType;
  /** What to give the page. */
  props: (page: JsonAnswer) => object;
  moduleId: string;
  /** Its name in the hidden-cards setting, when that is not the id. */
  card?: string;
  /** The page's heading when its card is not shown. */
  heading?: string;
  /** When it is not simply on with its module. */
  on?: (enabled: string[], features: JsonAnswer) => boolean;
  /** Its address works while it is off, for links the city has already sent. */
  opensAlways?: boolean;
  /** Other text for the switches that are on. */
  wording?: (features: JsonAnswer) => object | null;
  /** Old path names that open this page, e.g. `/code` for `/codification`. */
  aliases?: string[];
  /** Where an old address leads. */
  movedTo?: (search: URLSearchParams) => { tab: string; slug: string } | null;
  /** It opens one thing by its address, `/<id>/<thing>`. Without this, such an address is not found. */
  opensItems?: boolean;
  /** It draws the heading of the things on it. */
  headsOwnItems?: boolean;
  /** It takes payments, so "Pay a Bill" is offered. */
  paysBills?: boolean;
  /** Its place in the services menu. */
  launcher?: { order: number; label: string; href?: string };
  /** Its button at the top of the home page. */
  hero?: { order: number; label: string; primary?: boolean };
}

/** An entry of one of a module's lists: its place among the others, and what its own reader looks for. */
type Ordered = { order: number } & Record<string, JsonAnswer>;

interface SitePart {
  icons?: Record<string, { color: string; bg: string; border: string; glyph: JsonAnswer }>;
  sectionIcons?: Record<string, string>;
  actionLabels?: Record<string, string>;
  accountLinks?: Ordered[];
  switchesWhenOff?: Record<string, boolean>;
  tabs?: Omit<PublicTab, 'moduleId'>[];
  footer?: Ordered[];
  floating?: Ordered[];
}

const PARTS = Object.entries(import.meta.glob<SitePart>('../modules/*/site.{jsx,tsx}', { eager: true, import: 'default' }))
  .map(([path, part]) => ({ moduleId: path.split('/').at(-2)!, ...part }));  // the pattern puts a folder there

function inOrder<T extends { order: number }>(list: (part: SitePart) => T[] | undefined) {
  return PARTS
    .flatMap((part) => (list(part) || []).map((entry) => ({ ...entry, moduleId: part.moduleId })))
    .sort((a, b) => a.order - b.order);
}
const merged = (key: 'icons' | 'sectionIcons' | 'actionLabels') => Object.assign({}, ...PARTS.map((part) => part[key]));

export const ICONS: NonNullable<SitePart['icons']> = merged('icons');
export const SECTION_ICONS: Record<string, string> = merged('sectionIcons');
export const ACTION_LABELS: Record<string, string> = merged('actionLabels');
const ACCOUNT_LINKS = inOrder((part) => part.accountLinks);
/** The links that this person has the permission for. */
export const accountLinksFor = (me: Holder) => ACCOUNT_LINKS.filter((link) => hasPermission(me, link.permission));
export const FOOTER_LINKS = inOrder((part) => part.footer);
export const FLOATING_TOOLS = inOrder((part) => part.floating);
export const PUBLIC_TABS: PublicTab[] = inOrder((part) => part.tabs);

/** The switches, with those of the modules that are off. */
export function withModulesOff(features: Features, enabledIds: string[]): Features {
  const off = PARTS.filter((part) => part.switchesWhenOff && !enabledIds.includes(part.moduleId));
  return { ...features, ...Object.fromEntries(off.map((part) => [part.moduleId, part.switchesWhenOff!])) };
}
