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

export default function BrowseRentalsCard({ onBrowseRentals }: { onBrowseRentals: () => void }) {
  return (
    <div className="card">
      <h2>Reservations &amp; Rentals</h2>
      <p className="muted">See what the city rents and book it online.</p>
      <a className="btn primary" href="/reserve" onClick={(e) => { e.preventDefault(); onBrowseRentals(); }}>
        Browse reservations &amp; rentals
      </a>
    </div>
  );
}
