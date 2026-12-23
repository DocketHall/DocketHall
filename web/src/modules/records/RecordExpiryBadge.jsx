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

export default function ExpiryBadge({ flag }) {
  if (flag === 'expired') {
    return (
      <span
        className="badge"
        style={{ background: 'var(--cd-red-100)', color: 'var(--cd-red-800)', marginLeft: 6 }}
      >
        Expired
      </span>
    );
  }
  if (flag === 'expiring_soon') {
    return (
      <span
        className="badge"
        style={{ background: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)', marginLeft: 6 }}
      >
        Expiring Soon
      </span>
    );
  }
  return null;
}
