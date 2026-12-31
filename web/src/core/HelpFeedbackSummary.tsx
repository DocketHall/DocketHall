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

import React, { useState } from 'react';
import LoadError from './LoadError.jsx';
import { api } from './api.js';
import type { HelpFeedbackOut } from './apiTypes/index.js';

const HEADINGS = { no_results: 'Searches that found nothing', unhelpful: 'Marked not helpful', helpful: 'Marked helpful' };

/** What readers said, for whoever keeps the guides. Loaded only when opened. */
export default function HelpFeedbackSummary() {
  const [rows, setRows] = useState<{ kind: string; subject: string; hits: number }[] | null>(null);
  const [error, setError] = useState('');
  const load = () => {
    setError('');
    api<HelpFeedbackOut[]>('/api/docs/feedback').then((r) => setRows(Array.isArray(r) ? r : [])).catch((err: Error) => setError(err.message));
  };
  return (
    <details className="help-no-print" onToggle={(e) => { if (e.currentTarget.open) load(); }}>
      <summary>Reader feedback</summary>
      {error && <LoadError what="Reader feedback" message={error} onRetry={load} />}
      {rows && !rows.length && <p className="muted">No feedback yet.</p>}
      {Object.entries(HEADINGS).map(([kind, heading]) => {
        const list = (rows || []).filter((r) => r.kind === kind);
        return list.length > 0 && (
          <div key={kind}>
            <strong>{heading}</strong>
            <ul>{list.map((r) => <li key={r.subject}>{r.subject} ({r.hits})</li>)}</ul>
          </div>
        );
      })}
    </details>
  );
}
