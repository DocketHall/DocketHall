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

export const sectionId = (section: string) => `perm-section-${section}`;

/** A titled group of the application's fields. A Change button on the answers page returns to its title. */
export default function ApplicationSection({ section, title, children }: { section: string; title: string; children?: ReactNode }) {
  return (
    <fieldset className="form-section">
      <legend id={sectionId(section)}>{title}</legend>
      {children}
    </fieldset>
  );
}
