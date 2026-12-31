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

import { fireEvent, screen, waitFor } from '@testing-library/react';

/** Escape, pressed in the dialog, panel or menu on top: the focus gets there a moment after a test's click. */
export function pressEscape() {
  const open = [...document.querySelectorAll('[role="dialog"], [role="menu"]')].at(-1);
  fireEvent.keyDown(open?.contains(document.activeElement) ? document.activeElement : open ?? document.activeElement, { key: 'Escape' });
}

/**
 * The control for a row action: the row's button or link, or else its entry in a row menu,
 * which is opened and left open. A menu that was left open is closed first, since nothing behind it can be used.
 */
export function rowAction(name) {
  const inMenu = screen.queryByRole('menuitem', { name });
  if (inMenu) return inMenu;
  if (screen.queryByRole('menu')) pressEscape();
  const shown = screen.queryByRole('button', { name }) || screen.queryByRole('link', { name });
  if (shown) return shown;
  for (const opener of screen.queryAllByRole('button', { name: /^More actions/ })) {
    fireEvent.click(opener);
    const item = screen.queryByRole('menuitem', { name });
    if (item) return item;
    pressEscape();
  }
  throw new Error(`No row action named ${name}`);
}

export const findRowAction = (name) => waitFor(() => rowAction(name));
