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
 * Accessible loading skeleton wrapped with role="status" and a screen-reader label.
 */
export default function LoadingSkeleton({ variant = 'cards', label = 'Loading…', count = 3 }) {
  return (
    <div role="status" aria-live="polite" aria-busy="true">
      <span className="sr-only">{label}</span>
      {variant === 'table' ? (
        <div className="u-display-flex u-dir-column u-gap-50" aria-hidden="true">
          {Array.from({ length: count }).map((_, i) => (
            <div key={i} className="skeleton u-h-38px u-w-full" />
          ))}
        </div>
      ) : variant === 'detail' ? (
        <div className="u-display-flex u-dir-column u-gap-75" aria-hidden="true">
          <div className="skeleton u-h-28px u-w-55pct" />
          <div className="skeleton u-h-18px u-w-85pct" />
          <div className="skeleton u-h-18px u-w-72pct" />
          <div className="skeleton u-h-120px u-w-full" />
        </div>
      ) : (
        <div
          aria-hidden="true"
          className="u-display-grid u-cols-repeat-auto-fill-minmax-min-100pct-240px-1fr u-gap-85"
        >
          {Array.from({ length: count }).map((_, i) => (
            <div key={i} className="skeleton u-h-132px u-w-full u-radius-16px" />
          ))}
        </div>
      )}
    </div>
  );
}
