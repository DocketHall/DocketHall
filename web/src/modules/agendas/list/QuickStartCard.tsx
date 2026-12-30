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
  hasAnyAgenda: boolean;
  hasTemplate: boolean;
  hasFinalizedAgenda: boolean;
  queueOn: boolean;
  backlogOn: boolean;
  proposalsOn: boolean;
  queueLabel: string;
  setTab: (tab: string) => void;
  onOpenGuide: () => void;
  onNavigate: (hash: string) => void;
}

/** The four getting-started steps, until the person dismisses them. */
export default function QuickStartCard({
  hasAnyAgenda, hasTemplate, hasFinalizedAgenda, queueOn, backlogOn, proposalsOn, queueLabel,
  setTab, onOpenGuide, onNavigate,
}: QuickStartCardProps) {
  const [quickStartDismissed, setQuickStartDismissed] = useState(() => {
    try { return localStorage.getItem('dockethall.agendasQuickStartDismissed') === '1'; } catch { return false; }
  });

  if (quickStartDismissed) return null;

  return (
    <div className="card box-info">
      <div className="between gap-below">
        <div>
          <strong className="text-link">Getting Started with Agenda Management</strong>
          <div className="muted small-text">
            Four quick steps to set up your boards, build packets, and publish to the public.
          </div>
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
      <ol className="indented-list small-text">
        <li>
          <strong>Configure Boards, Sections &amp; Notice Window:</strong> Set your governing bodies, default time, and 72-hour posting notice under{' '}
          <button type="button" className="link-btn" onClick={() => onNavigate('#preferences-agenda')}>Agenda Preferences</button>.
        </li>
        <li>
          {hasAnyAgenda || hasTemplate ? '✓ ' : ''}
          <strong>Create an Agenda (or Starter Template):</strong> Use the <em>New Agenda</em> form below, then click <strong>Save as Template</strong> so future meetings start pre-populated.
        </li>
        <li>
          <strong>Add Items &amp; Supporting PDFs:</strong> Open an agenda to add items and attach backup files.
          {queueOn && (
            <>
              {' '}Pull {[backlogOn && 'scheduled recurring items', proposalsOn && 'council proposals'].filter(Boolean).join(' and ')} from{' '}
              <button type="button" className="link-btn" onClick={() => setTab('queue')}>{queueLabel}</button>.
            </>
          )}
        </li>
        <li>
          {hasFinalizedAgenda ? '✓ ' : ''}
          <strong>Finalize to Publish &amp; Record Minutes:</strong> Move the agenda to <strong>Finalized Agendas</strong> to publish packets and alert subscribers, then enter motions and votes in the <strong>Meeting &amp; Minutes</strong> tab after the meeting.
        </li>
      </ol>
    </div>
  );
}
