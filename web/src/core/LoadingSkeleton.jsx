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
        <div className="u-display-flex u-flex-direction-column u-gap-0p5rem" aria-hidden="true">
          {Array.from({ length: count }).map((_, i) => (
            <div key={i} className="skeleton u-height-38px u-width-100pct" />
          ))}
        </div>
      ) : variant === 'detail' ? (
        <div className="u-display-flex u-flex-direction-column u-gap-0p75rem" aria-hidden="true">
          <div className="skeleton u-height-28px u-width-55pct" />
          <div className="skeleton u-height-18px u-width-85pct" />
          <div className="skeleton u-height-18px u-width-72pct" />
          <div className="skeleton u-height-120px u-width-100pct" />
        </div>
      ) : (
        <div
          aria-hidden="true"
          className="u-display-grid u-grid-template-columns-repeat-auto-fill-minmax-min-100pct-240px-1fr u-gap-0p85rem"
        >
          {Array.from({ length: count }).map((_, i) => (
            <div key={i} className="skeleton u-height-132px u-width-100pct u-border-radius-16px" />
          ))}
        </div>
      )}
    </div>
  );
}
