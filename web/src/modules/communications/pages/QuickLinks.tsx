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
import { isExternalHttpUrl, safeHttpUrl } from '../../../core/safeUrl.js';
import type { QuickLink } from '../types.js';

export default function QuickLinks({ links }: { links: QuickLink[] }) {
  return (
    <div className="card">
      <h2 className="gap-below flush-top">Quick Links</h2>
      <div className="card-grid">
        {links.map((l) => {
          const safeUrl = safeHttpUrl(l.url) || '#';
          const isExternal = isExternalHttpUrl(safeUrl);
          return (
            <a
              key={l.id}
              href={safeUrl}
              target={isExternal ? '_blank' : undefined}
              rel={isExternal ? 'noreferrer' : undefined}
              className="surface item"
            >
              <strong className="text-accent">{l.label} <span aria-hidden="true">&rarr;</span></strong>
              {l.description && <div className="muted small-text gap-above-sm">{l.description}</div>}
              {isExternal && <span className="sr-only"> (opens in new tab)</span>}
            </a>
          );
        })}
      </div>
    </div>
  );
}
