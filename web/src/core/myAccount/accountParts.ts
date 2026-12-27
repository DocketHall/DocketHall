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

import type { AccountPart } from '../componentTypes.js';
import { hasPermission, type Holder } from '../roles.js';

/**
 * What each module adds to My Account, from src/modules/<module id>/account.jsx. Each may export:
 *   - order: its place on the page
 *   - feature: a switch of the module that all of this follows
 *   - needs: the module that must be on, when it is another one
 *   - permission: what a person needs for all of this
 *   - tiles(data): [{ label, value, detail, to | tab }]
 *   - tab: { id, label, list, Card }, a tab with the items of `list` in the summary. Card gets { user, items }.
 *   - links(data) and manages: buttons to its own pages, and what they are for, such as "permit applications"
 *   - matches: what is found by a verified email address, such as "records requests"
 *   - shortcut: { label, href }
 *   - unpaid(data): what can be paid, with view: { label, to | tab | href }
 *   - page: { id, title, text, Page }, which fills My Account
 *   - forms: { list, Card }, above the alert subscriptions
 */
const PARTS = Object.entries(import.meta.glob<Omit<AccountPart, 'moduleId'>>('../../modules/*/account.{jsx,tsx}', { eager: true, import: 'default' }))
  .map(([path, part]) => ({ moduleId: path.split('/').at(-2)!, ...part }))  // the pattern puts a folder there
  .sort((a, b) => a.order - b.order);

/** The parts whose switch is on, and which this person has the permission for. */
export const partsFor = (me: Holder, isOn: (moduleId: string, feature: string) => boolean) => PARTS.filter((part) => (
  (!part.feature || isOn(part.moduleId, part.feature)) && (!part.permission || hasPermission(me, part.permission))
));

export const isInstalled = (part: { needs?: string; moduleId: string }, enabledModules: string[]) => enabledModules.includes(part.needs || part.moduleId);
