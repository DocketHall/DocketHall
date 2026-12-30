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
import { holdFocus } from '../../../core/holdFocus.js';

interface QuickStartCardProps {
  onOpenGuide: () => void;
}

/** How an agenda gets from here to the public, for somebody new, until they dismiss it. */
export default function QuickStartCard({ onOpenGuide }: QuickStartCardProps) {
  const [quickStartDismissed, setQuickStartDismissed] = useState(() => {
    try { return localStorage.getItem('dockethall.agendasQuickStartDismissed') === '1'; } catch { return false; }
  });

  if (quickStartDismissed) return null;

  return (
    <div className="card box-info">
      <div className="between">
        <div>
          <strong>New here?</strong> Every meeting takes three steps:
          <ol className="indented-list flush-bottom">
            <li><strong>Build</strong> the agenda. Nobody outside the office sees it yet.</li>
            <li><strong>Publish</strong> it before the posting deadline. Subscribers get an email.</li>
            <li><strong>Write the minutes</strong> after the meeting.</li>
          </ol>
        </div>
        <div className="actions">
          <button type="button" className="btn sm" onClick={onOpenGuide}>Open Quick Guide</button>
          <button
            type="button"
            className="btn sm"
            aria-label="Dismiss getting started"
            onClick={(e) => {
              const restore = holdFocus(e.currentTarget);
              restore();
              setQuickStartDismissed(true);
              try { localStorage.setItem('dockethall.agendasQuickStartDismissed', '1'); } catch { /* ignore */ }
            }}
          >
            Dismiss
          </button>
        </div>
      </div>
    </div>
  );
}
