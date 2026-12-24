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
import LiveStatus from './LiveStatus.jsx';

/**
 * Accessible loading skeleton with a status message for screen readers.
 */
export default function LoadingSkeleton({ variant = 'cards', label = 'Loading…', count = 3 }) {
  return (
    <div>
      <LiveStatus className="sr-only">{label}</LiveStatus>
      {variant === 'table' ? (
        <div className="stack-md" aria-hidden="true">
          {Array.from({ length: count }).map((_, i) => (
            <div key={i} className="skeleton cor-skeleton-field" />
          ))}
        </div>
      ) : variant === 'detail' ? (
        <div className="stack" aria-hidden="true">
          <div className="skeleton cor-skeleton-title" />
          <div className="skeleton cor-skeleton-line" />
          <div className="skeleton cor-skeleton-line cor-skeleton-short" />
          <div className="skeleton cor-skeleton-block" />
        </div>
      ) : (
        <div
          aria-hidden="true"
          className="cor-skeleton-grid"
        >
          {Array.from({ length: count }).map((_, i) => (
            <div key={i} className="skeleton cor-skeleton-tile" />
          ))}
        </div>
      )}
    </div>
  );
}
