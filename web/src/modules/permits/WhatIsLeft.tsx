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

import React, { useEffect, useState } from 'react';
import { api } from '../../core/api.js';
import LoadError from '../../core/LoadError.jsx';

export interface Left {
  /** The status it is about, or "" when no other status comes next. */
  target: string;
  left: { text: string; tab: string }[];
}

const BEFORE: Record<string, string> = {
  approved: 'Before it can be approved:', issued: 'Before it can be issued:', closed: 'Before it can be closed:',
};

const TABS: Record<string, string> = {
  overview: 'Go to Overview & Review', planning: 'Go to Planning & Zoning', fees: 'Go to Fees & Escrow',
  workflow: 'Go to Workflow & Messages', inspections: 'Go to Inspections', documents: 'Go to Documents',
};

/** What the server says stands before the permit's next status. Asked again whenever the permit changes. */
export function useWhatIsLeft(permit: { id: number }) {
  const [answer, setAnswer] = useState<Left | null>(null);
  const [failed, setFailed] = useState(false);
  const [tries, setTries] = useState(0);
  useEffect(() => {
    let current = true;
    api<Left>(`/api/permits/${permit.id}/next`).then(
      (found) => { if (current) { setAnswer(found); setFailed(false); } },
      () => { if (current) { setAnswer(null); setFailed(true); } },
    );
    return () => { current = false; };
  }, [permit, tries]);
  return { answer, failed, retry: () => setTries((n) => n + 1) };
}

/** Everything in the way, each with a button to where it is settled. */
export default function WhatIsLeft({ answer, failed, retry, onOpenTab }: ReturnType<typeof useWhatIsLeft> & { onOpenTab: (tab: string) => void }) {
  if (failed) return <LoadError message="Could not check what is left to do on this permit." onRetry={retry} />;
  if (!answer?.left?.length) return null;
  return (
    <div className="gap-above-sm">
      <strong>{BEFORE[answer.target]}</strong>
      <ul className="flush">
        {answer.left.map(({ text, tab }) => (
          <li key={text}>
            {text}{' '}
            <button type="button" className="link-btn" aria-label={`${TABS[tab]}: ${text}`} onClick={() => onOpenTab(tab)}>{TABS[tab]}</button>
          </li>
        ))}
      </ul>
    </div>
  );
}
