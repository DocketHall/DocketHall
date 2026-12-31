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

import React from 'react';
import type { ReactNode } from 'react';
import Popover from '../../../core/Popover.jsx';

/** A button of the agenda's header that opens links, buttons and file boxes, which a menu of plain choices cannot hold. */
export default function HeaderMenu({ label, name, children }: { label: string; name: string; children: (close: () => void) => ReactNode }) {
  return (
    <Popover name={name} button={{ className: 'btn' }} label={<>{label} <span aria-hidden="true">▾</span></>} className="agd-menu panel stack-sm">
      {children}
    </Popover>
  );
}
