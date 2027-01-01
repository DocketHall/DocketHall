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

export default function ImportProgress({ progress }: { progress: ProgressInfo | null }) {
  if (!progress) return null;
  return (
    <div className="surface box-pad-sm gap-below" role="status">
      <div className="between small-text">
        <strong>{progress.label}</strong>
        <span className="muted">{progress.done} / {progress.total}</span>
      </div>
      <progress className="code-progress" aria-label={progress.label} value={progress.done} max={progress.total || 1} />
    </div>
  );
}
