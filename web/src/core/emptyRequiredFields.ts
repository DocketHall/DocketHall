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

// Safari tells VoiceOver that an empty required field is wrong ("invalid data") before anybody has typed in it,
// unless the page says it is not. So say so, until a form marks the field itself (FormError.jsx does).
const UNMARKED = ':is(input, select, textarea):required:not([aria-invalid])';

const unmark = (el: Element) => el.setAttribute('aria-invalid', 'false');

/** Watch the page for required fields that no form has judged yet. Returns a function that stops watching. */
export function watchRequiredFields(root: Document | Element = document) {
  root.querySelectorAll(UNMARKED).forEach(unmark);
  const observer = new MutationObserver((changes) => {
    for (const { type, target, addedNodes } of changes) {
      for (const node of type === 'attributes' ? [target] : addedNodes) {
        if (!(node instanceof Element)) continue;
        if (node.matches(UNMARKED)) unmark(node);
        if (type === 'childList') node.querySelectorAll(UNMARKED).forEach(unmark);
      }
    }
  });
  observer.observe(root, { childList: true, subtree: true, attributes: true, attributeFilter: ['aria-invalid', 'required'] });
  return () => observer.disconnect();
}
