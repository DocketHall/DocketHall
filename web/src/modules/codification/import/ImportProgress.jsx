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

export default function ImportProgress({ progressInfo }) {
  if (!progressInfo) return null;
  return (
    <div className="code-progress-wrap" role="status">
      <div className="between" style={{ fontSize: '.84rem' }}>
        <strong>{progressInfo.label}</strong>
        <span className="muted">{progressInfo.done} / {progressInfo.total}</span>
      </div>
      <div className="code-progress-bar">
        <div
          className="code-progress-fill"
          style={{ width: `${Math.max(6, Math.round((progressInfo.done / Math.max(1, progressInfo.total)) * 100))}%` }}
        />
      </div>
    </div>
  );
}
