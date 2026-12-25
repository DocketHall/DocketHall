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

/** What automatic checks cannot judge, shown beside their results. */
export default function PersonChecks() {
  return (
    <div className="small-text gap-below">
      <strong>A person must judge these:</strong>
      <ul className="indented-list">
        <li><strong>Reading order:</strong> a screen reader reads things in an order that makes sense.</li>
        <li><strong>Headings:</strong> each real heading is marked as one, and nothing else is.</li>
        <li><strong>Picture descriptions:</strong> each says what its picture shows or does.</li>
        <li><strong>Links:</strong> each makes sense when heard alone.</li>
        <li><strong>Color and contrast:</strong> text is easy to read, and nothing depends on color alone.</li>
      </ul>
    </div>
  );
}
