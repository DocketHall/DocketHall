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
import type { ProgressInfo } from './useImportRun.js';

export default function ImportProgress({ progressInfo }: { progressInfo: ProgressInfo | null }) {
  if (!progressInfo) return null;
  return (
    <div className="surface box-pad-sm gap-below" role="status">
      <div className="between small-text">
        <strong>{progressInfo.label}</strong>
        <span className="muted">{progressInfo.done} / {progressInfo.total}</span>
      </div>
      <progress className="code-progress" aria-label={progressInfo.label} value={progressInfo.done} max={progressInfo.total || 1} />
    </div>
  );
}
