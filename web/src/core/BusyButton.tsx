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

import React, { forwardRef } from 'react';
import type { ComponentPropsWithoutRef } from 'react';

export type BusyButtonProps = ComponentPropsWithoutRef<'button'> & { busy?: unknown; unavailable?: unknown };

/**
 * A button that stays focusable while unavailable. The native `disabled` attribute
 * drops keyboard focus to <body> (WCAG 2.4.3); `aria-disabled` does not. Use `busy`
 * for in-flight work and `unavailable` for states such as "already at the top".
 */
const BusyButton = forwardRef<HTMLButtonElement, BusyButtonProps>(function BusyButton(
  { busy = false, unavailable = false, onClick, type = 'button', children, ...rest },
  ref,
) {
  const blocked = Boolean(busy || unavailable);
  return (
    <button
      ref={ref}
      type={type}
      {...rest}
      aria-disabled={blocked || undefined}
      onClick={(e) => {
        // Also stops a submit button from submitting its form twice.
        if (blocked) {
          e.preventDefault();
          e.stopPropagation();
          return;
        }
        onClick?.(e);
      }}
    >
      {children}
    </button>
  );
});

export default BusyButton;
