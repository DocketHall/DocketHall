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
 * What each module shows on the pages every city shares, from src/modules/<module id>/site.jsx. These files load
 * with every page, so they hold only text, icons and lazy imports. Each may export:
 *   - icons: { [id]: { color, bg, border, glyph } }, and sectionIcons: { [staff page]: icon id }
 *   - actionLabels: { [category]: label } for Action Items
 *   - accountLinks: links to a person's own things, in the account menu
 *   - switchesWhenOff: the switches to assume while the module is off, for pages it shares with another module
 *   - tabs: its pages on the public site. See PublicTab.
 *   - footer: links in the footer, under one of its headings
 *   - floating: { order, tab, Tool }, a button over every public page but its own, while the page `tab` is on
 *
 * @typedef {object} PublicTab
 * @property {string} id Its address.
 * @property {number} order
 * @property {string} label
 * @property {string} description
 * @property {string} actionLabel
 * @property {string} category The filter that shows its card.
 * @property {any} Page
 * @property {(page: any) => object} props What to give the page.
 * @property {string} moduleId
 * @property {string} [card] Its name in the hidden-cards setting, when that is not the id.
 * @property {string} [heading] The page's heading when its card is not shown.
 * @property {(enabled: string[], features: any) => boolean} [on] When it is not simply on with its module.
 * @property {boolean} [opensAlways] Its address works while it is off, for links the city has already sent.
 * @property {(features: any) => object | null} [wording] Other text for the switches that are on.
 * @property {(search: URLSearchParams) => { tab: string, slug: string } | null} [movedTo] Where an old address leads.
 * @property {boolean} [headsOwnItems] It draws the heading of the things on it.
 * @property {boolean} [paysBills] It takes payments, so "Pay a Bill" is offered.
 * @property {{ order: number, label: string, href?: string }} [launcher] Its place in the services menu.
 * @property {{ order: number, label: string, primary?: boolean }} [hero] Its button at the top of the home page.
 */
const PARTS = Object.entries(import.meta.glob('../modules/*/site.{jsx,tsx}', { eager: true, import: 'default' }))
  .map(([path, part]) => ({ moduleId: path.split('/').at(-2), .../** @type {any} */ (part) }));

const inOrder = (key) => PARTS
  .flatMap((part) => (part[key] || []).map((entry) => ({ ...entry, moduleId: part.moduleId })))
  .sort((a, b) => a.order - b.order);
const merged = (key) => Object.assign({}, ...PARTS.map((part) => part[key]));

export const ICONS = merged('icons');
export const SECTION_ICONS = merged('sectionIcons');
export const ACTION_LABELS = merged('actionLabels');
export const ACCOUNT_LINKS = inOrder('accountLinks');
export const FOOTER_LINKS = inOrder('footer');
export const FLOATING_TOOLS = inOrder('floating');
/** @type {PublicTab[]} */
export const PUBLIC_TABS = inOrder('tabs');

/** The switches, with those of the modules that are off. */
export function withModulesOff(features, enabledIds) {
  const off = PARTS.filter((part) => part.switchesWhenOff && !enabledIds.includes(part.moduleId));
  return { ...features, ...Object.fromEntries(off.map((part) => [part.moduleId, part.switchesWhenOff])) };
}
