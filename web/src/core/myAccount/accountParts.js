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
 * What each module adds to My Account, from src/modules/<module id>/account.jsx. Each may export:
 *   - order: its place on the page
 *   - feature: a switch of the module that all of this follows
 *   - needs: the module that must be on, when it is another one
 *   - tiles(data): [{ label, value, detail, to | tab }]
 *   - tab: { id, label, list, Card }, a tab with the items of `list` in the summary. Card gets { user, items }.
 *   - links(data) and manages: buttons to its own pages, and what they are for, such as "permit applications"
 *   - matches: what is found by a verified email address, such as "FOIA requests"
 *   - shortcut: { label, href }
 *   - unpaid(data): what can be paid, with view: { label, to | tab | href }
 *   - page: { id, title, text, Page }, which fills My Account
 *   - forms: { list, Card }, above the alert subscriptions
 */
const PARTS = Object.entries(import.meta.glob('../../modules/*/account.{jsx,tsx}', { eager: true, import: 'default' }))
  .map(([path, part]) => ({ moduleId: path.split('/').at(-2), .../** @type {any} */ (part) }))
  .sort((a, b) => a.order - b.order);

/** The parts whose switch is on. */
export const switchedOnParts = (isOn) => PARTS.filter((part) => !part.feature || isOn(part.moduleId, part.feature));

export const isInstalled = (part, enabledModules) => enabledModules.includes(part.needs || part.moduleId);
