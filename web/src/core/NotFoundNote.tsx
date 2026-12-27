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

/**
 * Says that the address names something this page does not have, above what it does have. Every page that opens a record
 * by its address says it with this. `hint`: what to do instead, when more is known.
 */
export default function NotFoundNote({ what, hint = 'It may have been moved or removed, or the address may be wrong.' }: { what: string; hint?: string }) {
  return (
    <p className="box-info box-pad" role="status">
      <strong>That {what} was not found.</strong> {hint}
    </p>
  );
}
