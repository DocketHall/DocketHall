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
import type { ModuleList } from '../componentTypes.js';
import { safeHttpUrl } from '../safeUrl.js';
import { statusBadge } from './statusBadge.jsx';

/** What the person has with a module that supplies its own list, such as a garden plot. */
export default function ModuleListCard({ list }: { list: ModuleList }) {
  return (
    <div className="card">
      <h2 className="flush-top">{list.label} ({list.items.length})</h2>
      <ul className="note-list flush">
        {list.items.map((item, i) => (
          <li key={`${i}|${item.title}`} className="gap-below-sm">
            {safeHttpUrl(item.href) ? <a href={safeHttpUrl(item.href)}>{item.title}</a> : <strong>{item.title}</strong>}
            {item.detail && <span className="muted"> {item.detail}</span>}{' '}
            {item.status && statusBadge(item.status_kind, item.status)}
          </li>
        ))}
      </ul>
    </div>
  );
}
