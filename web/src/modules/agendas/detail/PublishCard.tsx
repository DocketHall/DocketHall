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
import BusyButton from '../../../core/BusyButton.jsx';
import LoadError from '../../../core/LoadError.jsx';
import type { Readiness } from '../types.js';

type Problem = Readiness['problems'][number];

interface PublishCardProps {
  readiness: Readiness | null;
  error: string;
  retry: () => void;
  busy: boolean;
  packetUrl: string;
  onFix: (problem: Problem) => void;
  onPublish: () => void;
}

const FIX_LABEL = { date: 'Set the date', recording: 'Go to the recording', item: 'Go to the item' };

/** Everything that keeps a draft from being published, each with the way to it, and the button. */
export default function PublishCard({ readiness, error, retry, busy, packetUrl, onFix, onPublish }: PublishCardProps) {
  const problems = readiness?.problems || [];
  return (
    <div className="card gap-below">
      <h2 className="flush-top gap-below-sm">Ready to publish?</h2>
      {error && <LoadError message={error} onRetry={retry} />}
      {problems.length > 0 ? (
        <div id="publish-problems">
          <p className="flush-top">Fix these first:</p>
          <ul className="stack-sm">
            {problems.map((p) => (
              <li key={`${p.fix}-${p.item_id}-${p.text}`}>
                {p.text}{' '}
                <button type="button" className="link-btn" onClick={() => onFix(p)}>
                  {FIX_LABEL[p.fix]}<span className="sr-only">: {p.text}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : readiness && <p className="flush-top">Nothing is missing. Read the packet through once, then publish.</p>}
      {readiness?.notes.map((note) => <p key={note} className="muted small-text">{note}</p>)}
      <div className="actions">
        <a className="btn" href={packetUrl} target="_blank" rel="noreferrer">Full Packet PDF<span className="sr-only"> (opens in new tab)</span></a>
        <BusyButton
          type="button"
          className="btn primary"
          busy={busy}
          unavailable={problems.length > 0}
          aria-describedby={problems.length ? 'publish-problems' : undefined}
          onClick={onPublish}
        >
          Publish Agenda
        </BusyButton>
      </div>
    </div>
  );
}
