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
        <div style={{ display: 'flex', flexDirection: 'column', gap: '.5rem' }} aria-hidden="true">
          {Array.from({ length: count }).map((_, i) => (
            <div key={i} className="skeleton" style={{ height: 38, width: '100%' }} />
          ))}
        </div>
      ) : variant === 'detail' ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '.75rem' }} aria-hidden="true">
          <div className="skeleton" style={{ height: 28, width: '55%' }} />
          <div className="skeleton" style={{ height: 18, width: '85%' }} />
          <div className="skeleton" style={{ height: 18, width: '72%' }} />
          <div className="skeleton" style={{ height: 120, width: '100%' }} />
        </div>
      ) : (
        <div
          aria-hidden="true"
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 240px), 1fr))',
            gap: '.85rem',
          }}
        >
          {Array.from({ length: count }).map((_, i) => (
            <div key={i} className="skeleton" style={{ height: 132, width: '100%', borderRadius: 16 }} />
          ))}
        </div>
      )}
    </div>
  );
}
